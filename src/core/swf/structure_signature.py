"""
Copyright (c) Modding Forge
"""

import jpype

from .swf_document import SwfDocument


class StructureSignature:
    """
    Describes a character by what reskinners leave alone: its kind, its names and the
    names on its timeline, but neither its id nor its look.
    """

    SHAPE_PREFIXES: tuple[str, ...] = ("DefineShape", "DefineMorphShape")
    """Type prefixes of shapes, whose exact type changes when they are redrawn."""

    SHAPE_KIND: str = "shape"
    """Kind of all shapes."""

    BITMAP_KIND: str = "bitmap"
    """Kind of all bitmaps."""

    BITMAP_PREFIX: str = "DefineBits"
    """Type prefix of bitmaps, whose exact type changes when they are replaced."""

    TEXT_TYPE: str = "DefineEditText"
    """Type of text fields."""

    FRAME_LABEL: str = "FrameLabel"
    """Name of the tag that labels a frame."""

    @staticmethod
    def get_kind(character_type: str) -> str:
        """
        Args:
            character_type (str): Type of a character (see `SwfDocument.get_type()`).

        Returns:
            str: Kind of the character: its type, or one name for all types of shapes
                and one for all types of bitmaps.
        """

        if character_type.startswith(StructureSignature.SHAPE_PREFIXES):
            return StructureSignature.SHAPE_KIND

        if character_type.startswith(StructureSignature.BITMAP_PREFIX):
            return StructureSignature.BITMAP_KIND

        return character_type

    @staticmethod
    def compute(
        document: SwfDocument, character_id: int, names: dict[int, str]
    ) -> tuple[str, ...]:
        """
        Computes the signature of a character.

        Args:
            document (SwfDocument): File of the character.
            character_id (int): Id of a defined character.
            names (dict[int, str]): Ids of exported characters mapped to their names.

        Returns:
            tuple[str, ...]: The signature; its first item is the kind.
        """

        kind: str = StructureSignature.get_kind(document.get_type(character_id))
        name: str = names.get(character_id, "")
        tag: jpype.JObject = document.get_tag(character_id)
        if kind == StructureSignature.TEXT_TYPE:
            return kind, name, str(tag.variableName or "")

        if kind != SwfDocument.SPRITE_TYPE:
            return kind, name

        labels: list[str] = [
            str(sub_tag.getLabelName())
            for sub_tag in tag.getTags()
            if str(sub_tag.getTagName()) == StructureSignature.FRAME_LABEL
        ]
        instances: list[str] = [
            f"{placement.frame}:{placement.instance_name}"
            for placement in document.get_placements(character_id)
            if placement.instance_name
        ]

        return kind, name, str(int(tag.frameCount)), *labels, *instances
