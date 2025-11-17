# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import ast
import logging
import mccabe
from pylsp import hookimpl, lsp

log = logging.getLogger(__name__)

THRESHOLD = "threshold"
DEFAULT_THRESHOLD = 15


@hookimpl
def pylsp_lint(config, workspace, document):
    """Run mccabe complexity checking on the given document."""
    threshold = config.plugin_settings('mccabe', document_path=document.path).get(THRESHOLD, DEFAULT_THRESHOLD)
    diagnostics = []
    
    try:
        tree = ast.parse(document.source)
        visitor = mccabe.PathGraphingAstVisitor()
        visitor.preorder(tree, visitor)
        
        for graph in visitor.graphs.values():
            if graph.complexity() > threshold:
                diagnostics.append({
                    'source': 'mccabe',
                    'code': 'C901',
                    'message': f"Cyclomatic complexity too high: {graph.complexity()} > {threshold}",
                    'range': {
                        'start': {'line': graph.lineno - 1, 'character': 0},
                        'end': {'line': graph.lineno - 1, 'character': 0},
                    },
                    'severity': lsp.DiagnosticSeverity.Warning,
                })
    except SyntaxError:
        # If there's a syntax error, the AST can't be parsed - we'll let other
        # linting tools handle that case
        pass
        
    return diagnostics
