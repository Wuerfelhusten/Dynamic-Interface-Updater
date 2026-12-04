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

    NewInUpdate = "new_in_update"
    """
    The new version adds its own version of a file the old versions lacked; the
    reskin's file has no common base with it and is kept (it overrides the new one).
    """

    RemovedInUpdate = "removed_in_update"
    """The new version of the mod no longer has the file."""

    Excluded = "excluded"
    """The package leaves the file out of the update; the reskin's file is kept."""

    ForcedReplaced = "forced_replaced"
    """
    The package demands the new version of the file; it replaces the reskin's file,
    which has to be restyled again.
    """

    Failed = "failed"
    """The file could not be updated."""
