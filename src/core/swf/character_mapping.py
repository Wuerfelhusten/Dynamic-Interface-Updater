"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from .match_rule import MatchRule


class CharacterMapping(BaseModel, frozen=True):
    """
    Result of matching the characters of a source file with those of a target file.
    """

    pairs: dict[int, int]
    """Ids of the source file mapped to the ids of their counterparts in the target."""

    rules: dict[int, MatchRule]
    """Ids of the source file mapped to the rule that matched them."""

    unmatched_source: list[int]
    """Ids of the source file without a counterpart, for example removed characters."""

    unmatched_target: list[int]
    """Ids of the target file without a counterpart, for example added characters."""

    contradictions: dict[int, int]
    """
    Ids of the source file mapped to a different target that a name suggested; only in
    files of the same lineage, where the id decided.
    """

    def get_target(self, source_id: int) -> Optional[int]:
        """
        Args:
            source_id (int): Id of a character of the source file.

        Returns:
            Optional[int]: Id of its counterpart in the target file, if any.
        """

        return self.pairs.get(source_id)

    def get_source(self, target_id: int) -> Optional[int]:
        """
        Args:
            target_id (int): Id of a character of the target file.

        Returns:
            Optional[int]: Id of its counterpart in the source file, if any.
        """

        for source_id, mapped_target_id in self.pairs.items():
            if mapped_target_id == target_id:
                return source_id

        return None
