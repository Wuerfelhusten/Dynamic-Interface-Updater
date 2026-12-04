"""
Copyright (c) Modding Forge
"""

import jpype


class ReferenceReplacer:
    """
    Replaces the character references of tags.
    """

    MAX_CHARACTER_ID: int = 65535
    """Largest character id an SWF file can hold."""

    @staticmethod
    def replace(tag: jpype.JObject, references: list[int], targets: list[int]) -> None:
        """
        Replaces references of a tag. Swaps over unused ids, so that a target that
        equals another reference is not replaced again.

        Args:
            tag (jpype.JObject): Tag to change.
            references (list[int]): Referenced ids to replace.
            targets (list[int]): New ids, in the order of the references.

        Raises:
            ValueError: When no free ids are left to swap the references.
        """

        if not references:
            return

        first_free_id: int = max(references + targets) + 1
        if first_free_id + len(references) > ReferenceReplacer.MAX_CHARACTER_ID:
            raise ValueError("No free character ids left to swap the references.")

        for offset, reference in enumerate(references):
            tag.replaceCharacter(reference, first_free_id + offset)

        for offset, target in enumerate(targets):
            tag.replaceCharacter(first_free_id + offset, target)
