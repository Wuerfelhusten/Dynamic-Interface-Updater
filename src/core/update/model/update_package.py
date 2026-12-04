"""
Copyright (c) Modding Forge
"""

from typing import ClassVar

from pydantic import BaseModel

from .update_file import UpdateFile


class UpdatePackage(BaseModel, frozen=True):
    """
    Manifest of an update package (`update.json`): updates reskins of one or more old
    versions of a mod to its new version.
    """

    FORMAT_VERSION: ClassVar[int] = 2
    """Current version of the package format."""

    MANIFEST_NAME: ClassVar[str] = "update.json"
    """File name of the manifest in the package."""

    SUMMARY_NAME: ClassVar[str] = "SUMMARY.md"
    """File name of the readable summary in the package."""

    format_version: int
    """Version of the package format."""

    tool_version: str
    """Version of the tool that created the package."""

    mod_name: str
    """Name of the mod."""

    target_version: str
    """New version of the mod."""

    source_versions: list[str]
    """Old versions of the mod that reskins can be updated from."""

    files: list[UpdateFile]
    """SWF files of the mod."""
