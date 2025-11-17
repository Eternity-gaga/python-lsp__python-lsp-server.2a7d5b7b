# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import logging
import re
from pylsp import hookimpl, _utils

log = logging.getLogger(__name__)

SPHINX = re.compile(r"\s*:param\s+(?P<param>\w+):\s*(?P<doc>[^\n]+)")
EPYDOC = re.compile(r"\s*@param\s+(?P<param>\w+):\s*(?P<doc>[^\n]+)")
GOOGLE = re.compile(r"\s*(?P<param>\w+).*:\s*(?P<doc>[^\n]+)")

DOC_REGEX = [SPHINX, EPYDOC, GOOGLE]


@hookimpl
def pylsp_signature_help(config, document, position):
    """Return signature help based on the function call at the given position."""
    code_position = _utils.position_to_jedi_linecolumn(document, position)
    signatures = document.jedi_script().get_signatures(**code_position)
    
    if not signatures:
        return None
    
    s = signatures[0]
    sig = {
        'label': s.to_string(),
        'documentation': _utils.format_docstring(s.docstring()),
        'parameters': []
    }
    
    for param in s.params:
        param_doc = _param_docs(s.docstring(), param.name)
        sig['parameters'].append({
            'label': param.to_string(),
            'documentation': _utils.format_docstring(param_doc or param.docstring())
        })
    
    return {
        'signatures': [sig],
        'activeSignature': 0,
        'activeParameter': s.index if hasattr(s, 'index') else 0
    }


def _param_docs(docstring, param_name):
    for line in docstring.splitlines():
        for regex in DOC_REGEX:
            m = regex.match(line)
            if not m:
                continue
            if m.group("param") != param_name:
                continue
            return m.group("doc") or ""
