"""
Copyright (c) Modding Forge
"""

import hashlib
from typing import Optional

from core.swf.character_mapping import CharacterMapping
from core.swf.swf_document import SwfDocument

from .element_labeler import ElementLabeler


class DiffContext:
    """
    Source and target file of a comparison with their character mapping and labels.
    """

    NEW_PREFIX: str = "new:"
    """Prefix of references to characters that only exist in the target file."""

    source: SwfDocument
    """File the changes start from."""

    target: SwfDocument
    """File the changes lead to."""

    mapping: CharacterMapping
    """Characters of the source mapped to those of the target."""

    source_labeler: ElementLabeler
    """Readable names of the source's characters."""

    target_labeler: ElementLabeler
    """Readable names of the target's characters."""

    __sources_by_target: dict[int, int]

    def __init__(
        self, source: SwfDocument, target: SwfDocument, mapping: CharacterMapping
    ) -> None:
        """
        Args:
            source (SwfDocument): File the changes start from.
            target (SwfDocument): File the changes lead to.
            mapping (CharacterMapping): Characters of the source mapped to the target.
        """

        self.source = source
        self.target = target
        self.mapping = mapping
        self.source_labeler = ElementLabeler(source)
        self.target_labeler = ElementLabeler(target)
        self.__sources_by_target = {
            target_id: source_id for source_id, target_id in mapping.pairs.items()
        }
        self.__sources_by_target[SwfDocument.ROOT_ID] = SwfDocument.ROOT_ID

    def get_source_id(self, target_id: int) -> Optional[int]:
        """
        Args:
            target_id (int): Id of a character of the target.

        Returns:
            Optional[int]: Id of its counterpart in the source, if any.
        """

        return self.__sources_by_target.get(target_id)

    def get_target_reference(self, target_id: int) -> str:
        """
        Writes a reference to a target character in terms of the source: the id of its
        counterpart, or `new:<target id>` if it only exists in the target.

        Args:
            target_id (int): Id of the target character.

        Returns:
            str: The reference.
        """

        # Display states without a character (FFDec writes -1) have no reference.
        if target_id < SwfDocument.ROOT_ID:
            return str(target_id)

        source_id: Optional[int] = self.get_source_id(target_id)
        if source_id is None:
            return f"{DiffContext.NEW_PREFIX}{target_id}"

        return str(source_id)

    @staticmethod
    def hash_bytes(data: bytes) -> str:
        """
        Args:
            data (bytes): Data to hash.

        Returns:
            str: SHA-1 hash of the data, as hex.
        """

        return hashlib.sha1(data).hexdigest()
