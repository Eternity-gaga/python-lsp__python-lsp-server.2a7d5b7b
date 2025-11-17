# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import io
import logging
from contextlib import contextmanager
import os
import re
import uuid
import functools
from typing import Literal, Optional, Generator, Callable, List
from threading import RLock

import jedi

from . import lsp, uris, _utils

log = logging.getLogger(__name__)

DEFAULT_AUTO_IMPORT_MODULES = ["numpy"]

# TODO: this is not the best e.g. we capture numbers
RE_START_WORD = re.compile("[A-Za-z_0-9]*$")
RE_END_WORD = re.compile("^[A-Za-z_0-9]*")


def lock(method):
    """Define an atomic region over a method."""

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


class Workspace:
    M_PUBLISH_DIAGNOSTICS = 'textDocument/publishDiagnostics'
    M_PROGRESS = '$/progress'
    M_INITIALIZE_PROGRESS = 'window/workDoneProgress/create'
    M_APPLY_EDIT = 'workspace/applyEdit'
    M_SHOW_MESSAGE = 'window/showMessage'

    def __init__(self, root_uri, endpoint, config=None):
        self._root_uri = root_uri
        self._root_path = uris.to_fs_path(root_uri)
        self._endpoint = endpoint
        self._config = config or {}
        self._documents = {}
        self._notebooks = {}
        self._cell_documents = {}
        self._environments = {}
        self._lock = RLock()

    def _rope_autoimport(self, rope_config: Optional, memory: bool=False,
        feature: Literal['completions', 'code_actions']='completions'):
        # Rope is an optional dependency
        try:
            from rope.contrib.autoimport.sqlite import AutoImport
        except ImportError:
            return None

        if not rope_config:
            return None

        autoimport = AutoImport(
            project=self._rope_project_builder(rope_config),
            memory=memory,
            project_file=rope_config.get('ropeFolder')
        )
        if feature == 'completions':
            return autoimport.search_full
        return autoimport.get_modules

    def _rope_project_builder(self, rope_config):
        # Rope is an optional dependency
        try:
            from rope.base.project import Project
        except ImportError:
            return None

        return lambda: Project(
            self._root_path,
            ropefolder=rope_config.get('ropeFolder'),
            **rope_config.get('ropeProject', {})
        )

    @property
    def documents(self):
        return self._documents

    @property
    def root_path(self):
        return self._root_path

    @property
    def root_uri(self):
        return self._root_uri

    def is_local(self):
        return self._root_uri.startswith('file:')

    def get_document(self, doc_uri):
        with self._lock:
            if doc_uri in self._documents:
                return self._documents[doc_uri]
            return self._create_document(doc_uri)

    def get_cell_document(self, doc_uri):
        with self._lock:
            return self._cell_documents.get(doc_uri)

    def get_maybe_document(self, doc_uri):
        with self._lock:
            return self._documents.get(doc_uri)

    def put_document(self, doc_uri, source, version=None):
        with self._lock:
            self._documents[doc_uri] = self._create_document(doc_uri, source, version)

    def put_notebook_document(self, doc_uri, notebook_type, cells, version=None, metadata=None):
        with self._lock:
            self._notebooks[doc_uri] = self._create_notebook_document(
                doc_uri, notebook_type, cells, version, metadata
            )

    @contextmanager
    def temp_document(self, source, path=None):
        try:
            doc_uri = f"file:///{uuid.uuid4()}.py" if path is None else uris.from_fs_path(path)
            self.put_document(doc_uri, source)
            yield self.get_document(doc_uri)
        finally:
            self.rm_document(doc_uri)

    def add_notebook_cells(self, doc_uri, cells, start):
        with self._lock:
            notebook = self._notebooks[doc_uri]
            notebook.add_cells(cells, start)

    def remove_notebook_cells(self, doc_uri, start, delete_count):
        with self._lock:
            notebook = self._notebooks[doc_uri]
            notebook.remove_cells(start, delete_count)

    def update_notebook_metadata(self, doc_uri, metadata):
        with self._lock:
            notebook = self._notebooks[doc_uri]
            notebook.metadata = metadata

    def put_cell_document(self, doc_uri, notebook_uri, language_id, source, version=None):
        with self._lock:
            self._cell_documents[doc_uri] = self._create_cell_document(
                doc_uri, notebook_uri, language_id, source, version
            )

    def rm_document(self, doc_uri):
        with self._lock:
            self._documents.pop(doc_uri, None)
            self._notebooks.pop(doc_uri, None)
            self._cell_documents.pop(doc_uri, None)

    def update_document(self, doc_uri, change, version=None):
        with self._lock:
            doc = self._documents[doc_uri]
            doc.apply_change(change)
            doc.version = version

    def update_config(self, settings):
        with self._lock:
            self._config.update(settings or {})
            for doc in self._documents.values():
                doc.update_config(settings)

    def apply_edit(self, edit):
        return self._endpoint.request(self.M_APPLY_EDIT, {'edit': edit})

    def publish_diagnostics(self, doc_uri, diagnostics):
        self._endpoint.notify(self.M_PUBLISH_DIAGNOSTICS, {'uri': doc_uri, 'diagnostics': diagnostics})

    @contextmanager
    def report_progress(self, title: str, message: Optional[str]=None,
        percentage: Optional[int]=None, skip_token_initialization: bool=False
        ) -> Generator[Callable[[str, Optional[int]], None], None, None]:
        token = self._progress_begin(title, message, percentage, skip_token_initialization)
        try:
            yield functools.partial(self._progress_report, token)
        finally:
            self._progress_end(token)

    def _progress_begin(self, title: str, message: Optional[str]=None,
        percentage: Optional[int]=None, skip_token_initialization: bool=False
        ) -> str:
        token = str(uuid.uuid4())
        if not skip_token_initialization:
            self._endpoint.request(self.M_INITIALIZE_PROGRESS, {'token': token})
        self._endpoint.notify(self.M_PROGRESS, {
            'token': token,
            'value': {
                'kind': 'begin',
                'title': title,
                'message': message,
                'percentage': percentage,
            }
        })
        return token

    def _progress_report(self, token: str, message: Optional[str]=None,
        percentage: Optional[int]=None) -> None:
        self._endpoint.notify(self.M_PROGRESS, {
            'token': token,
            'value': {
                'kind': 'report',
                'message': message,
                'percentage': percentage,
            }
        })

    def _progress_end(self, token: str, message: Optional[str]=None) -> None:
        self._endpoint.notify(self.M_PROGRESS, {
            'token': token,
            'value': {
                'kind': 'end',
                'message': message,
            }
        })

    def show_message(self, message, msg_type=lsp.MessageType.Info):
        self._endpoint.notify(self.M_SHOW_MESSAGE, {
            'type': msg_type.value,
            'message': message
        })

    def source_roots(self, document_path):
        """Return the source roots for the given document."""
        files = _utils.find_parents(self._root_path, document_path, ['setup.py', 'pyproject.toml']) or []
        if files:
            return [os.path.dirname(f) for f in files]
        return [self._root_path]

    def _create_document(self, doc_uri, source=None, version=None):
        return Document(
            doc_uri,
            self,
            source=source,
            version=version,
            local=self.is_local(),
            rope_project_builder=self._rope_project_builder(self._config.get('rope', {}))
        )

    def _create_notebook_document(self, doc_uri, notebook_type, cells, version=None, metadata=None):
        return Notebook(
            doc_uri,
            notebook_type,
            self,
            cells=cells,
            version=version,
            metadata=metadata
        )

    def _create_cell_document(self, doc_uri, notebook_uri, language_id, source=None, version=None):
        return Cell(
            doc_uri,
            notebook_uri,
            language_id,
            self,
            source=source,
            version=version,
            local=self.is_local(),
            rope_project_builder=self._rope_project_builder(self._config.get('rope', {}))
        )

    def close(self):
        with self._lock:
            self._documents.clear()
            self._notebooks.clear()
            self._cell_documents.clear()
            self._environments.clear()


class Document:
    def __init__(
        self,
        uri,
        workspace,
        source=None,
        version=None,
        local=True,
        extra_sys_path=None,
        rope_project_builder=None,
    ):
        self.uri = uri
        self.version = version
        self.path = uris.to_fs_path(uri)
        self.dot_path = _utils.path_to_dot_name(self.path)
        self.filename = os.path.basename(self.path)
        self.shared_data = {}

        self._config = workspace._config
        self._workspace = workspace
        self._local = local
        self._source = source
        self._extra_sys_path = extra_sys_path or []
        self._rope_project_builder = rope_project_builder
        self._lock = RLock()

    def __str__(self):
        return str(self.uri)

    def _rope_resource(self, rope_config):
        # pylint: disable=import-outside-toplevel
        from rope.base import libutils

        return libutils.path_to_resource(
            self._rope_project_builder(rope_config), self.path
        )

    @property
    @lock
    def lines(self):
        return self.source.splitlines(True)

    @property
    @lock
    def source(self):
        if self._source is None:
            with io.open(self.path, "r", encoding="utf-8") as f:
                return f.read()
        return self._source

    def update_config(self, settings):
        self._config.update((settings or {}).get("pylsp", {}))

    @lock
    def apply_change(self, change):
        """Apply a change to the document."""
        text = change["text"]
        change_range = change.get("range")

        if not change_range:
            # The whole file has changed
            self._source = text
            return

        start_line = change_range["start"]["line"]
        start_col = change_range["start"]["character"]
        end_line = change_range["end"]["line"]
        end_col = change_range["end"]["character"]

        # Check for an edit occuring at the very end of the file
        if start_line == len(self.lines):
            self._source = self.source + text
            return

        new = io.StringIO()

        # Iterate over the existing document until we hit the edit range,
        # at which point we write the new text, then loop until we hit
        # the end of the range and continue writing.
        for i, line in enumerate(self.lines):
            if i < start_line:
                new.write(line)
                continue

            if i > end_line:
                new.write(line)
                continue

            if i == start_line:
                new.write(line[:start_col])
                new.write(text)

            if i == end_line:
                new.write(line[end_col:])

        self._source = new.getvalue()

    def offset_at_position(self, position):
        """Return the byte-offset pointed at by the given position."""
        return position["character"] + len("".join(self.lines[: position["line"]]))

    def word_at_position(self, position):
        """Get the word under the cursor returning the start and end positions."""
        if position["line"] >= len(self.lines):
            return ""

        line = self.lines[position["line"]]
        i = position["character"]
        # Split word in two
        start = line[:i]
        end = line[i:]

        # Take end of start and start of end to find word
        # These are guaranteed to match, even if they match the empty string
        m_start = RE_START_WORD.findall(start)
        m_end = RE_END_WORD.findall(end)

        return m_start[0] + m_end[-1]

    @lock
    def jedi_names(self, all_scopes=False, definitions=True, references=False):
        script = self.jedi_script()
        return script.get_names(
            all_scopes=all_scopes, definitions=definitions, references=references
        )

    @lock
    def jedi_script(self, position=None, use_document_path=False):
        extra_paths = []
        environment_path = None
        env_vars = None

        if self._config:
            jedi_settings = self._config.plugin_settings(
                "jedi", document_path=self.path
            )
            jedi.settings.auto_import_modules = jedi_settings.get(
                "auto_import_modules", DEFAULT_AUTO_IMPORT_MODULES
            )
            environment_path = jedi_settings.get("environment")
            # Jedi itself cannot deal with homedir-relative paths.
            # On systems, where it is expected, expand the home directory.
            if environment_path and os.name != "nt":
                environment_path = os.path.expanduser(environment_path)

            extra_paths = jedi_settings.get("extra_paths") or []
            env_vars = jedi_settings.get("env_vars")

        # Drop PYTHONPATH from env_vars before creating the environment because that makes
        # Jedi throw an error.
        if env_vars is None:
            env_vars = os.environ.copy()
        env_vars.pop("PYTHONPATH", None)

        environment = (
            self.get_enviroment(environment_path, env_vars=env_vars)
            if environment_path
            else None
        )
        sys_path = self.sys_path(environment_path, env_vars=env_vars) + extra_paths
        project_path = self._workspace.root_path

        # Extend sys_path with document's path if requested
        if use_document_path:
            sys_path += [os.path.normpath(os.path.dirname(self.path))]

        kwargs = {
            "code": self.source,
            "path": self.path,
            "environment": environment,
            "project": jedi.Project(path=project_path, sys_path=sys_path),
        }

        if position:
            # Deprecated by Jedi to use in Script() constructor
            kwargs += _utils.position_to_jedi_linecolumn(self, position)

        return jedi.Script(**kwargs)

    def get_enviroment(self, environment_path=None, env_vars=None):
        # TODO(gatesn): #339 - make better use of jedi environments, they seem pretty powerful
        if environment_path is None:
            environment = jedi.api.environment.get_cached_default_environment()
        else:
            if environment_path in self._workspace._environments:
                environment = self._workspace._environments[environment_path]
            else:
                environment = jedi.api.environment.create_environment(
                    path=environment_path, safe=False, env_vars=env_vars
                )
                self._workspace._environments[environment_path] = environment

        return environment

    def sys_path(self, environment_path=None, env_vars=None):
        # Copy our extra sys path
        # TODO: when safe to break API, use env_vars explicitly to pass to create_environment
        path = list(self._extra_sys_path)
        environment = self.get_enviroment(
            environment_path=environment_path, env_vars=env_vars
        )
        path.extend(environment.get_sys_path())
        return path


class Notebook:
    """Represents a notebook."""

    def __init__(
        self, uri, notebook_type, workspace, cells=None, version=None, metadata=None
    ):
        self.uri = uri
        self.notebook_type = notebook_type
        self.workspace = workspace
        self.version = version
        self.cells = cells or []
        self.metadata = metadata or {}
        self._lock = RLock()

    def __str__(self):
        return "Notebook with URI '%s'" % str(self.uri)

    def add_cells(self, new_cells: List, start: int) -> None:
        self.cells[start:start] = new_cells

    def remove_cells(self, start: int, delete_count: int) -> None:
        del self.cells[start : start + delete_count]

    def cell_data(self):
        """Extract current cell data.

        Returns a dict (ordered by cell position) where the key is the cell uri and the
        value is a dict with line_start, line_end, and source attributes.
        """
        cell_data = {}
        current_line = 0
    
        for cell in self.cells:
            cell_uri = cell["document"]
            cell_document = self.workspace.get_cell_document(cell_uri)
        
            if cell_document is None:
                continue
            
            line_count = cell_document.line_count
            start_line = current_line
            end_line = start_line + line_count - 1
        
            cell_data[cell_uri] = {
                "line_start": start_line,
                "line_end": end_line,
                "source": cell_document.source
            }
        
            # Move to next cell's start line (current end + 1 for newline)
            current_line = end_line + 1
        
        return cell_data

    @lock
    def jedi_names(
        self,
        up_to_cell_uri: Optional[str] = None,
        all_scopes=False,
        definitions=True,
        references=False,
    ):
        """
        Get the names in the notebook up to a certain cell.

        Parameters
        ----------
        up_to_cell_uri: str, optional
            The cell uri to stop at. If None, all cells are considered.
        """
        for cell in self.cells:
            cell_document = self.workspace.get_cell_document(cell_uri)
            names.update(cell_document.jedi_names(all_scopes, definitions, references))
            if cell_uri == up_to_cell_uri:
                break
        return set(name.name for name in names)


class Cell(Document):
    """
    Represents a cell in a notebook.

    Notes
    -----
    We inherit from Document for now to get the same API. However, a cell document differs from text documents in that
    they have a language id.
    """

    def __init__(
        self,
        uri,
        notebook_uri,
        language_id,
        workspace,
        source=None,
        version=None,
        local=True,
        extra_sys_path=None,
        rope_project_builder=None,
    ):
        super().__init__(
            uri, workspace, source, version, local, extra_sys_path, rope_project_builder
        )
        self.language_id = language_id
        self.notebook_uri = notebook_uri

    @property
    @lock
    def line_count(self):
        """ "Return the number of lines in the cell document."""
        return len(self.source.split("\n"))
