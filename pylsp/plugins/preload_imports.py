# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import logging
from pylsp import hookimpl

log = logging.getLogger(__name__)

MODULES = [
    "OpenGL",
    "PIL",
    "array",
    "audioop",
    "binascii",
    "cPickle",
    "cStringIO",
    "cmath",
    "collections",
    "datetime",
    "errno",
    "exceptions",
    "gc",
    "imageop",
    "imp",
    "itertools",
    "marshal",
    "math",
    "matplotlib",
    "mmap",
    "mpmath",
    "msvcrt",
    "networkx",
    "nose",
    "nt",
    "numpy",
    "operator",
    "os",
    "os.path",
    "pandas",
    "parser",
    "rgbimg",
    "scipy",
    "signal",
    "skimage",
    "sklearn",
    "statsmodels",
    "strop",
    "sympy",
    "sys",
    "thread",
    "time",
    "wx",
    "xxsubtype",
    "zipimport",
    "zlib",
]


@hookimpl
def pylsp_settings():
    # Setup default modules to preload, and rope extension modules
    return {
        "plugins": {"preload": {"modules": MODULES}},
        "rope": {"extensionModules": MODULES},
    }


@hookimpl
def pylsp_initialize(config):
    """TODO: Implement this function"""
    log.info("Initializing Python LSP configuration")
    # The config parameter contains the server configuration
    # We could perform additional initialization here if needed
    # For now, we'll just log the initialization and do nothing else
    pass
