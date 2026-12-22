"""
Copyright (c) Cutleast
"""

from argparse import Namespace
from typing import Optional, override

from cutleast_core_lib.core.config.base_config import BaseConfig


class Config(BaseConfig):
    """
    General configuration of DIU.
    """

    debug_mode: bool = False
    """Toggles debug logging."""

    def apply_from_namespace(self, namespace: Namespace) -> None:
        """
        Applies configuration from command line arguments.

        Args:
            namespace (Namespace): Command line arguments.
        """

        debug_mode: Optional[bool] = getattr(namespace, "debug", None)
        if debug_mode:
            self.debug_mode = True

    @override
    @staticmethod
    def get_config_name() -> str:
        return "config.json"
