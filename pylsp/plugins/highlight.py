# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import logging
from pylsp import hookimpl, lsp, _utils

log = logging.getLogger(__name__)


@hookimpl
def pylsp_document_highlight(document, position):
    """Return all references of the symbol under the cursor in the document."""
    word = document.word_at_position(position)
    if not word:
        return []

    highlights = []
    lines = document.lines
    for line_num, line in enumerate(lines):
        start = 0
        while True:
            found = line.find(word, start)
            if found == -1:
                break
            # Check if it's a whole word match
            if (found == 0 or not line[found-1].isidentifier()) and \
               (found + len(word) >= len(line) or not line[found + len(word)].isidentifier()):
                highlights.append({
                    'range': {
                        'start': {'line': line_num, 'character': found},
                        'end': {'line': line_num, 'character': found + len(word)}
                    },
                    'kind': lsp.DocumentHighlightKind.Text
                })
            start = found + len(word)

    return highlights
