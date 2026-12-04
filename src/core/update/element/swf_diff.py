"""
Copyright (c) Modding Forge
"""

from collections import Counter

from pydantic import BaseModel

from .element_change import ElementChange
from .element_kind import ElementKind


class SwfDiff(BaseModel, frozen=True):
    """
    Changes between a source and a target SWF file, ordered by element.
    """

    changes: list[ElementChange]
    """The changes."""

    def get_changes(self, kind: ElementKind) -> list[ElementChange]:
        """
        Args:
            kind (ElementKind): Kind of the elements.

        Returns:
            list[ElementChange]: The changes of elements of the kind.
        """

        return [change for change in self.changes if change.key.kind == kind]

    def count_by_kind(self) -> dict[ElementKind, int]:
        """
        Returns:
            dict[ElementKind, int]: Number of changes for every element kind with any.
        """

        return dict(Counter(change.key.kind for change in self.changes))
