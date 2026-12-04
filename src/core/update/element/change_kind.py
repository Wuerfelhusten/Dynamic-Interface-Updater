"""
Copyright (c) Modding Forge
"""

from enum import StrEnum
from typing import Optional, Self


class ChangeKind(StrEnum):
    """
    Kind of a change of an element between two files.
    """

    Changed = "changed"
    """The element exists in both files with different values."""

    Added = "added"
    """The element only exists in the target file."""

    Removed = "removed"
    """The element only exists in the source file."""

    @classmethod
    def between(cls, before: Optional[str], after: Optional[str]) -> Self:
        """
        Determines the kind of change between two values of an element.

        Args:
            before (Optional[str]): Value in the source, None if the element is missing.
            after (Optional[str]): Value in the target, None if the element is missing.

        Returns:
            Self: The kind of change.
        """

        if before is None:
            return cls.Added

        if after is None:
            return cls.Removed

        return cls.Changed
