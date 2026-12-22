"""
Copyright (c) Modding Forge
"""

from enum import StrEnum


class MergeOutcome(StrEnum):
    """
    Outcome of merging a change of the update into a reskin.
    """

    Applied = "applied"
    """The reskin did not touch the element; the update's change is applied."""

    Merged = "merged"
    """Both changed different parts of a script; the changes of both are kept."""

    AlreadyPresent = "already_present"
    """The reskin already has the update's result; nothing to do."""

    ConflictUpdate = "conflict_update"
    """Both changed the element differently; the update's change is applied."""

    ConflictReskin = "conflict_reskin"
    """Both changed the element differently; the reskin's version is kept."""

    @property
    def writes(self) -> bool:
        """Whether the update's change is written into the reskin."""

        return self in (
            MergeOutcome.Applied,
            MergeOutcome.Merged,
            MergeOutcome.ConflictUpdate,
        )

    @property
    def is_conflict(self) -> bool:
        """Whether update and reskin changed the element differently."""

        return self in (MergeOutcome.ConflictUpdate, MergeOutcome.ConflictReskin)
