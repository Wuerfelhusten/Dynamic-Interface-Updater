"""
Copyright (c) Modding Forge
"""

from enum import StrEnum


class FileHandling(StrEnum):
    """
    How the creator of an update package wants a file of reskins handled.
    """

    Merge = "merge"
    """The update's changes are merged into the reskin's file."""

    Exclude = "exclude"
    """The file is left out of the update; the reskin's file is kept unchanged."""

    Replace = "replace"
    """
    The reskin's file is replaced by the new version, for files whose changes can not
    be merged sensibly; reskinners restyle it again.
    """
