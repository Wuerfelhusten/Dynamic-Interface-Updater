"""
Copyright (c) Modding Forge
"""

from difflib import SequenceMatcher

from .structure_signature import StructureSignature
from .swf_document import SwfDocument


class OrderAligner:
    """
    Finds counterparts by the order of the definitions in both files. Inserting or
    removing characters shifts the ids of all later ones, but not their order.
    """

    PAIR_KIND: str = "pair"
    """Kind of the signature of characters that are matched already."""

    @staticmethod
    def align(
        source: SwfDocument, target: SwfDocument, pairs: dict[int, int]
    ) -> list[tuple[int, int]]:
        """
        Aligns the definitions of both files.

        Args:
            source (SwfDocument): File whose characters are matched.
            target (SwfDocument): File the characters are matched in.
            pairs (dict[int, int]): Known counterparts, which anchor the others.

        Returns:
            list[tuple[int, int]]: Ids of both files that correspond.
        """

        source_ids: list[int] = source.definition_order
        target_ids: list[int] = target.definition_order
        source_signatures: list[tuple[str, ...]] = OrderAligner.__sign(
            source, source_ids, {source_id: source_id for source_id in pairs}
        )
        target_signatures: list[tuple[str, ...]] = OrderAligner.__sign(
            target,
            target_ids,
            {target_id: source_id for source_id, target_id in pairs.items()},
        )

        aligned: list[tuple[int, int]] = []
        for operation, i1, i2, j1, j2 in SequenceMatcher(
            None, source_signatures, target_signatures, autojunk=False
        ).get_opcodes():
            # A gap of equal kinds in equal number was edited, not rebuilt.
            if operation == "equal" or (
                operation == "replace"
                and [signature[0] for signature in source_signatures[i1:i2]]
                == [signature[0] for signature in target_signatures[j1:j2]]
            ):
                aligned.extend(zip(source_ids[i1:i2], target_ids[j1:j2]))

        return aligned

    @staticmethod
    def __sign(
        document: SwfDocument, character_ids: list[int], anchors: dict[int, int]
    ) -> list[tuple[str, ...]]:
        """
        Args:
            document (SwfDocument): A file.
            character_ids (list[int]): Ids of its characters.
            anchors (dict[int, int]): Matched ids mapped to the source ids of the pairs.

        Returns:
            list[tuple[str, ...]]: Signatures of the characters.
        """

        names: dict[int, str] = {
            character_id: name for name, character_id in document.exports.items()
        }

        return [
            (OrderAligner.PAIR_KIND, str(anchors[character_id]))
            if character_id in anchors
            else StructureSignature.compute(document, character_id, names)
            for character_id in character_ids
        ]
