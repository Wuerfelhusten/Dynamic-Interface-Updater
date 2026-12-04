"""
Copyright (c) Modding Forge
"""

import hashlib
from collections.abc import Mapping
from typing import Optional

import jpype

from .swf_document import SwfDocument


class TagFingerprint:
    """
    Computes fingerprints of characters that are independent of their own ids, so that
    equal characters of two files have equal fingerprints.
    """

    MAX_CHARACTER_ID: int = 65535
    """Largest character id an SWF file can hold."""

    @staticmethod
    def compute(
        document: SwfDocument,
        character_id: int,
        mapping: Optional[Mapping[int, int]] = None,
    ) -> Optional[str]:
        """
        Computes the fingerprint of a character: the hash of its re-serialized defining
        tag without its own id. With a mapping, the character's references are replaced
        by the mapped ids first, so the result equals the fingerprint (without mapping)
        of an equal character of the other file.

        Args:
            document (SwfDocument): File that defines the character.
            character_id (int): Id of the character.
            mapping (Optional[Mapping[int, int]], optional):
                Ids of this file mapped to ids of another file. Defaults to None.

        Raises:
            KeyError: When the file does not define the character.
            ValueError: When no free ids are left to swap the references.

        Returns:
            Optional[str]:
                The fingerprint, or None when the mapping lacks a reference of the
                character.
        """

        references: list[int] = document.get_references(character_id)
        tag: jpype.JObject = document.get_tag(character_id).cloneTag()

        if mapping is not None:
            if any(reference not in mapping for reference in references):
                return None

            TagFingerprint.__replace_references(
                tag, references, [mapping[reference] for reference in references]
            )

        # Re-serialize also unmapped tags, so that both sides of a comparison are
        # written by the same code instead of comparing original bytes with written ones.
        tag.setModified(True)

        return hashlib.sha1(bytes(tag.getData())[2:]).hexdigest()

    @staticmethod
    def __replace_references(
        tag: jpype.JObject, references: list[int], targets: list[int]
    ) -> None:
        """
        Replaces the references of a tag. Swaps over unused ids, so that a target that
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
        if first_free_id + len(references) > TagFingerprint.MAX_CHARACTER_ID:
            raise ValueError("No free character ids left to swap the references.")

        for offset, reference in enumerate(references):
            tag.replaceCharacter(reference, first_free_id + offset)

        for offset, target in enumerate(targets):
            tag.replaceCharacter(first_free_id + offset, target)
