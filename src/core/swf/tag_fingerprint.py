"""
Copyright (c) Modding Forge
"""

import hashlib
from collections.abc import Mapping
from typing import Optional

import jpype

from .reference_replacer import ReferenceReplacer
from .swf_document import SwfDocument


class TagFingerprint:
    """
    Computes fingerprints of characters that are independent of their own ids, so that
    equal characters of two files have equal fingerprints.
    """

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

            ReferenceReplacer.replace(
                tag, references, [mapping[reference] for reference in references]
            )

        # Re-serialize also unmapped tags, so that both sides of a comparison are
        # written by the same code instead of comparing original bytes with written ones.
        tag.setModified(True)

        return hashlib.sha1(bytes(tag.getData())[2:]).hexdigest()
