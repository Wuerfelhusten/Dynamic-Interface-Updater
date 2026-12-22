"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from .conflict_choice import ConflictChoice


class MergePolicy(BaseModel, frozen=True):
    """
    Decides conflicts between the update and the reskin.
    """

    default: Optional[ConflictChoice] = None
    """
    Side that wins conflicts without an own choice; None lets the side win that the
    element belongs to (see `Ownership`).
    """

    choices: dict[str, ConflictChoice] = {}
    """Ids of single conflicts mapped to the side that wins them."""

    script_choices: dict[str, str] = {}
    """
    Keys of conflicts in scripts (see `ScriptConflict.key`) mapped to the code the user
    decided for.
    """

    def choose(self, conflict_id: str, owner: ConflictChoice) -> ConflictChoice:
        """
        Args:
            conflict_id (str): Id of a conflict.
            owner (ConflictChoice): Side the element belongs to.

        Returns:
            ConflictChoice: The side that wins the conflict.
        """

        return self.choices.get(conflict_id, self.default or owner)
