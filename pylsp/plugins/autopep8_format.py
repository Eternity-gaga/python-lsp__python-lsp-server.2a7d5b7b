# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import logging

import pycodestyle
from autopep8 import fix_code, continued_indentation as autopep8_c_i

from pylsp import hookimpl
from pylsp._utils import get_eol_chars

log = logging.getLogger(__name__)


@hookimpl(tryfirst=True)  # Prefer autopep8 over YAPF
def pylsp_format_document(
    config, workspace, document, options
):  # pylint: disable=unused-argument
    with workspace.report_progress("format: autopep8"):
        log.info("Formatting document %s with autopep8", document)
        return _format(config, document)


@hookimpl(tryfirst=True)  # Prefer autopep8 over YAPF
def pylsp_format_range(
    config, workspace, document, range, options
):  # pylint: disable=redefined-builtin,unused-argument
    log.info("Formatting document %s in range %s with autopep8", document, range)

    # First we 'round' the range up/down to full lines only
    range["start"]["character"] = 0
    range["end"]["line"] += 1
    range["end"]["character"] = 0

    # Add 1 for 1-indexing vs LSP's 0-indexing
    line_range = (range["start"]["line"] + 1, range["end"]["line"] + 1)
    return _format(config, document, line_range=line_range)


def _format(config, document, line_range=None):
    """Format a document with autopep8.

    Args:
        config: Configuration dictionary
        document: The document to be formatted
        line_range: Optional line range (start_line, end_line) to format (1-based)
    
    Returns:
        List of TextEdit objects with the formatting changes
    """
    # Get the document source and EOL characters
    source = document.source
    if source is None:
        return []
    eol_chars = get_eol_chars(source)

    # Get autopep8 configuration
    options = _autopep8_config(config, document)
    if line_range:
        options['line_range'] = list(line_range)

    # Format the code
    new_source = fix_code(source, options=options)

    # Return empty list if no changes
    if new_source == source:
        return []

    # Calculate the range covering the entire document
    lines = document.lines
    last_line = len(lines) - 1
    end_char = len(lines[-1]) if last_line >= 0 else 0

    return [{
        'range': {
            'start': {'line': 0, 'character': 0},
            'end': {'line': last_line, 'character': end_char}
        },
        'newText': new_source
    }]


def _autopep8_config(config, document=None):
    # We user pycodestyle settings to avoid redefining things
    path = document.path if document is not None else None
    settings = config.plugin_settings("pycodestyle", document_path=path)
    options = {
        "exclude": settings.get("exclude"),
        "hang_closing": settings.get("hangClosing"),
        "ignore": settings.get("ignore"),
        "max_line_length": settings.get("maxLineLength"),
        "select": settings.get("select"),
        "aggressive": settings.get("aggressive"),
    }

    # Filter out null options
    return {k: v for k, v in options.items() if v}
