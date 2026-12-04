"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from .file_handling import FileHandling
from .update_file_source import UpdateFileSource


class UpdateFile(BaseModel, frozen=True):
    """
    SWF file of a mod in an update package: its new version and its old versions.
    """

    path: str
    """Path relative to the mod's data folder, with `/`."""

    target_sha256: Optional[str]
    """SHA-256 hash of the new version, as hex; None if the file was removed."""

    target_package_path: Optional[str]
    """Path of the new version in the package; None if the file was removed."""

    sources: list[UpdateFileSource]
    """Old versions of the file; empty if the file is new."""

    handling: FileHandling = FileHandling.Merge
    """How reskins' versions of the file are handled."""

    @property
    def is_new(self) -> bool:
        """Whether the file only exists in the new version of the mod."""

        return not self.sources

    @property
    def is_removed(self) -> bool:
        """Whether the file does not exist in the new version of the mod."""

        return self.target_sha256 is None
