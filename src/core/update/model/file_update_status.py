"""
Copyright (c) Modding Forge
"""

from enum import StrEnum


class FileUpdateStatus(StrEnum):
    """
    Result of updating a file of a reskin.
    """

    Updated = "updated"
    """The update's changes were merged into the reskin."""

    Replaced = "replaced"
    """The file equals an old version; it is replaced by the new version."""

    AlreadyUpdated = "already_updated"
    """The file already equals the new version, or the update does not change it."""

    NotInUpdate = "not_in_update"
    """The update does not contain the file; it is kept as it is."""

    RemovedInUpdate = "removed_in_update"
    """The new version of the mod no longer has the file."""

    Failed = "failed"
    """The file could not be updated."""
