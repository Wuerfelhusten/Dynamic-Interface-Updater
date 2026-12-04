"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel

from .conflict_choice import ConflictChoice


class MergePolicy(BaseModel, frozen=True):
    """
    Decides conflicts between the update and the reskin.
    """

    default: ConflictChoice = ConflictChoice.Update
    """Side that wins conflicts without an own choice."""

    choices: dict[str, ConflictChoice] = {}
    """Ids of single conflicts mapped to the side that wins them."""

    def choose(self, conflict_id: str) -> ConflictChoice:
        """
        Args:
            conflict_id (str): Id of a conflict.

        Returns:
            ConflictChoice: The side that wins the conflict.
        """

        return self.choices.get(conflict_id, self.default)
