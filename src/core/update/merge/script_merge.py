"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel

from .script_conflict import ScriptConflict


class ScriptMerge(BaseModel, frozen=True):
    """
    Result of merging the update's and the reskin's changes of a script.
    """

    source: str
    """The merged source code."""

    normalized: dict[str, str]
    """
    Names of the members mapped to the normalized code they must have; members with code
    the user wrote are missing.
    """

    conflicts: list[ScriptConflict]
    """Members both changed in ways that do not fit together, decided or not."""

    @property
    def is_decided(self) -> bool:
        """Whether no conflict is left."""

        return all(conflict.choice is not None for conflict in self.conflicts)
