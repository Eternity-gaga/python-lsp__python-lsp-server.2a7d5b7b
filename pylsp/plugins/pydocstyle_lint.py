# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import contextlib
import logging
import os
import re
import sys

import pydocstyle
from pylsp import hookimpl, lsp

log = logging.getLogger(__name__)

# PyDocstyle is a little verbose in debug message
pydocstyle_logger = logging.getLogger(pydocstyle.utils.__name__)
pydocstyle_logger.setLevel(logging.INFO)

DEFAULT_MATCH_RE = pydocstyle.config.ConfigurationParser.DEFAULT_MATCH_RE
DEFAULT_MATCH_DIR_RE = pydocstyle.config.ConfigurationParser.DEFAULT_MATCH_DIR_RE


@hookimpl
def pylsp_settings():
    # Default pydocstyle to disabled
    return {"plugins": {"pydocstyle": {"enabled": False}}}


@hookimpl
def pylsp_lint(config, workspace, document):
    """Run pydocstyle linting and return diagnostics."""
    settings = config.plugin_settings('pydocstyle')
    if not settings.get('enabled', False):
        return []

    path = document.path
    source = document.source

    # Get pydocstyle configuration options
    match_re = settings.get('match', DEFAULT_MATCH_RE)
    match_dir_re = settings.get('matchDir', DEFAULT_MATCH_DIR_RE)
    ignore = settings.get('ignore')
    select = settings.get('select')
    convention = settings.get('convention')

    arguments = []
    if match_re != DEFAULT_MATCH_RE:
        arguments.extend(['--match', match_re])
    if match_dir_re != DEFAULT_MATCH_DIR_RE:
        arguments.extend(['--match-dir', match_dir_re])
    if ignore:
        arguments.extend(['--ignore', ','.join(ignore)])
    if select:
        arguments.extend(['--select', ','.join(select)])
    if convention:
        arguments.extend(['--convention', convention])

    diagnostics = []
    with _patch_sys_argv(arguments):
        try:
            conf = pydocstyle.config.ConfigurationParser()
            conf.parse()
            checker = pydocstyle.checker.Checker(
                source=source,
                filename=path,
                options=conf.get_default_run_configuration(),
            )
            for error in checker.check_source():
                diagnostics.append(_parse_diagnostic(document, error))
        except Exception as e:
            log.warning("pydocstyle error: %s", e)

    return diagnostics


def _parse_diagnostic(document, error):
    lineno = error.definition.start - 1
    line = document.lines[0] if document.lines else ""

    start_character = len(line) - len(line.lstrip())
    end_character = len(line)

    return {
        "source": "pydocstyle",
        "code": error.code,
        "message": error.message,
        "severity": lsp.DiagnosticSeverity.Warning,
        "range": {
            "start": {"line": lineno, "character": start_character},
            "end": {"line": lineno, "character": end_character},
        },
    }


@contextlib.contextmanager
def _patch_sys_argv(arguments):
    old_args = sys.argv

    # Preserve argv[0] since it's the executable
    sys.argv = old_args[0:1] + arguments

    try:
        yield
    finally:
        sys.argv = old_args
