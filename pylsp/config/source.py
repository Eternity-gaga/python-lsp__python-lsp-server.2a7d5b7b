# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import configparser
import logging
import os
import sys

log = logging.getLogger(__name__)


class ConfigSource:
    """Base class for implementing a config source."""

    def __init__(self, root_path):
        """Initialize the config source with the root path."""
        self.root_path = root_path

    def user_config(self):
        """Return user-level (i.e. home directory) configuration."""
        return {}

    def project_config(self, document_path):
        """Return project-level (i.e. workspace directory) configuration."""
        return {}

    @classmethod
    def read_config_from_files(cls, files):
        """Read configuration from multiple files and merge them."""
        config = configparser.ConfigParser()
        for filename in files:
            if os.path.isfile(filename):
                try:
                    config.read(filename)
                except configparser.Error:
                    log.warning("Failed to read config from %s", filename)
        return config

    @classmethod
    def parse_config(cls, config, key, options):
        """Parse the config with the given options."""
        config_dict = {}
        for option, opt_type in options.items():
            value = cls._get_opt(config, key, option, opt_type)
            cls._set_opt(config_dict, option, value)
        return config_dict

    @classmethod
    def _get_opt(cls, config, key, option, opt_type):
        """Get an option from a configparser with the given type."""
        if not config.has_section(key):
            return None

        if opt_type == list:
            return cls._parse_list_opt(config.get(key, option, fallback=None))
        try:
            return opt_type(config.get(key, option, fallback=None))
        except (ValueError, TypeError):
            return None

    @classmethod
    def _parse_list_opt(cls, string):
        """Parse a string into a list, splitting by commas and stripping whitespace."""
        if not string:
            return []
        return [item.strip() for item in string.split(",") if item.strip()]

    @classmethod
    def _set_opt(cls, config_dict, path, value):
        """Set the value in the dictionary at the given path if the value is not None."""
        if value is not None:
            config_dict[path] = value
