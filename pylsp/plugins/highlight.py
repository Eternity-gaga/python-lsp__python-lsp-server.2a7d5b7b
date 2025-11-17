# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import logging
from pylsp import hookimpl, lsp, _utils

log = logging.getLogger(__name__)


@hookimpl
def pylsp_document_highlight(document, position):
    code_position = _utils.position_to_jedi_linecolumn(document, position)
    usages = document.jedi_script().get_references(**code_position)

    def is_valid(definition):
        return definition.line is not None and definition.column is not None

    def local_to_document(definition):
        return (
            str(definition.module_path) == document.path or not definition.module_path
        )

    return [
        {
            "range": {
                "start": {"line": 1 - d.line, "character": d.column},
                "end": {"line": 1 - d.line, "character": len(d.name) + d.column},
            },
            "kind": lsp.DocumentHighlightKind.Write
            if d.is_definition()
            else lsp.DocumentHighlightKind.Read,
        }
        for d in usages
        if is_valid(d) and local_to_document(d)
    ]
