# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.
# pylint: disable=import-outside-toplevel

import logging
import sys
from functools import lru_cache
from typing import List, Mapping, Sequence, Union

import pluggy
from pluggy._hooks import HookImpl

from pylsp import _utils, hookspecs, uris, PYLSP

# See compatibility note on `group` keyword:
#   https://docs.python.org/3/library/importlib.metadata.html#entry-points
if sys.version_info < (3, 10):  # pragma: no cover
    from importlib_metadata import entry_points
else:  # pragma: no cover
    from importlib.metadata import entry_points


log = logging.getLogger(__name__)

# Sources of config, first source overrides next source
DEFAULT_CONFIG_SOURCES = ["pycodestyle"]


class PluginManager(pluggy.PluginManager):
    def _hookexec(
        self,
        hook_name: str,
        methods: Sequence[HookImpl],
        kwargs: Mapping[str, object],
        firstresult: bool,
    ) -> Union[object, List[object]]:
        # called from all hookcaller instances.
        # enable_tracing will set its own wrapping function at self._inner_hookexec
        try:
            return self._inner_hookexec(hook_name, methods, kwargs, firstresult)
        except Exception as e:  # pylint: disable=broad-except
            log.warning(f"Failed to load hook {hook_name}: {e}", exc_info=True)
            return []


class Config:

    def __init__(self, root_uri, init_opts, process_id, capabilities):
        """Initialize the configuration with root URI, initialization options,
        process ID and client capabilities."""
        self._root_uri = root_uri
        self._init_opts = init_opts
        self._process_id = process_id
        self._capabilities = capabilities
        self._settings = {}
        self._disabled_plugins = []
        self._plugin_manager = PluginManager(PYLSP)
        self._plugin_manager.add_hookspecs(hookspecs)
        self._load_plugins()

    @property
    def disabled_plugins(self):
        """Return a list of disabled plugins."""
        return self._disabled_plugins

    @property
    def plugin_manager(self):
        """Return the plugin manager instance."""
        return self._plugin_manager

    @property
    def init_opts(self):
        """Return the initialization options."""
        return self._init_opts

    @property
    def root_uri(self):
        """Return the root URI."""
        return self._root_uri

    @property
    def process_id(self):
        """Return the process ID."""
        return self._process_id

    @property
    def capabilities(self):
        """Return the capabilities."""
        return self._capabilities

    @lru_cache(maxsize=32)
    def settings(self, document_path=None):
        """Settings are constructed from a few sources:

            1. User settings, found in user's home directory
            2. Plugin settings, reported by PyLS plugins
            3. LSP settings, given to us from didChangeConfiguration
            4. Project settings, found in config files in the current project.

        Since this function is nondeterministic, it is important to call
        settings.cache_clear() when the config is updated
        """
        settings = self._settings
        if document_path:
            parent_configs = self.find_parents(document_path, DEFAULT_CONFIG_SOURCES)
            for config_file in parent_configs:
                # TODO: Load and merge settings from config files
                pass
        return settings

    def find_parents(self, path, names):
        """Find configuration files in parent directories matching the given names."""
        # TODO: Implement actual file system traversal
        return []

    def plugin_settings(self, plugin, document_path=None):
        """Return settings for a specific plugin."""
        return self.settings(document_path=document_path).get(plugin, {})

    def update(self, settings):
        """Recursively merge the given settings into the current settings."""
        _utils.merge_dicts(self._settings, settings)
        self.settings.cache_clear()
        self._update_disabled_plugins()

    def _update_disabled_plugins(self):
        """Update the list of disabled plugins based on current settings."""
        self._disabled_plugins = [
            plugin for plugin in self._plugin_manager.list_name_plugin()
            if not self.settings().get(plugin, {}).get('enabled', True)
        ]

    def _load_plugins(self):
        """Load plugins under the given namespace."""
        for entry_point in entry_points(group=PYLSP):
            try:
                self._plugin_manager.register(entry_point.load())
            except Exception as e:  # pylint: disable=broad-except
                log.warning("Failed to load plugin %s: %s", entry_point.name, e, exc_info=True)
