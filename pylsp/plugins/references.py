# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import logging
from pylsp import hookimpl, uris, _utils

log = logging.getLogger(__name__)


@hookimpl
def pylsp_references(document, position, exclude_declaration):
    """Find all references in the document to the symbol under the cursor."""
    references = []
    word = document.word_at_position(position)
    
    if not word:
        return references
    
    # Find all occurrences of the word in the document
    for occurrence_pos in document.word_occurrences(word):
        # Skip the declaration if requested
        if exclude_declaration and occurrence_pos == position:
            continue
            
        references.append({
            'uri': document.uri,
            'range': {
                'start': {'line': occurrence_pos['line'], 'character': occurrence_pos['character']},
                'end': {'line': occurrence_pos['line'], 'character': occurrence_pos['character'] + len(word)}
            }
        })
    
    return references
