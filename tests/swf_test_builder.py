"""
Copyright (c) Modding Forge
"""

from typing import Optional, Self

import jpype

from core.swf.swf_document import SwfDocument


class SwfTestBuilder:
    """
    Builds small SWF files with FFDec's current library for tests. Characters are
    defined in the order of the calls, like a build tool would write them.
    """

    SHAPE_SVG: str = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40" '
        'viewBox="0 0 40 40"><rect width="40" height="40" fill="{color}"/></svg>'
    )
    """Template of the square that fills a shape; `{color}` is its fill color."""

    __swf: jpype.JObject
    __exports: dict[str, int]
    __root_placements: list[tuple[int, int, Optional[str]]]

    def __init__(self) -> None:
        """
        Starts an empty file (version 10, one frame, 400 x 300 pixels).
        """

        self.__swf = SwfTestBuilder.__get_class("SWF")()
        self.__swf.version = 10
        self.__swf.frameRate = 30.0
        self.__swf.frameCount = 1
        self.__swf.hasEndTag = True
        self.__swf.compression = SwfTestBuilder.__get_class("SWFCompression").NONE
        self.__swf.displayRect = SwfTestBuilder.__get_class("types.RECT")(
            0, 8000, 0, 6000
        )
        self.__exports = {}
        self.__root_placements = []

    def add_shape(self, character_id: int, color: str) -> Self:
        """
        Defines a shape: a square filled with a color.

        Args:
            character_id (int): Id of the shape.
            color (str): Fill color, for example `#ff0000`.

        Returns:
            Self: This builder.
        """

        shape: jpype.JObject = SwfTestBuilder.__get_class("tags.DefineShapeTag")(
            self.__swf
        )
        shape.shapeId = character_id
        shape.shapeBounds = SwfTestBuilder.__get_class("types.RECT")(0, 800, 0, 800)
        SwfTestBuilder.__get_class("importers.svg.SvgImporter")().importSvg(
            shape, SwfTestBuilder.SHAPE_SVG.format(color=color), True
        )
        self.__swf.addTag(shape)

        return self

    def add_sprite(
        self,
        character_id: int,
        children: list[tuple[int, int, Optional[str]]],
        positions: Optional[dict[int, tuple[int, int]]] = None,
    ) -> Self:
        """
        Defines a sprite with one frame.

        Args:
            character_id (int): Id of the sprite.
            children (list[tuple[int, int, Optional[str]]]):
                Placements of the sprite: depth, id of the placed character and instance
                name.
            positions (Optional[dict[int, tuple[int, int]]], optional):
                Depths mapped to the position (in twips) of their placement. Defaults to
                None.

        Returns:
            Self: This builder.
        """

        if positions is None:
            positions = {}

        sprite: jpype.JObject = SwfTestBuilder.__get_class("tags.DefineSpriteTag")(
            self.__swf
        )
        sprite.spriteId = character_id
        sprite.frameCount = 1
        for depth, child_id, name in children:
            sprite.addTag(
                self.__create_placement(depth, child_id, name, positions.get(depth))
            )
        sprite.addTag(SwfTestBuilder.__get_class("tags.ShowFrameTag")(self.__swf))
        self.__swf.addTag(sprite)

        return self

    def add_text(self, character_id: int, text: str) -> Self:
        """
        Defines a text field without font.

        Args:
            character_id (int): Id of the text field.
            text (str): Initial text.

        Returns:
            Self: This builder.
        """

        text_field: jpype.JObject = SwfTestBuilder.__get_class("tags.DefineEditTextTag")(
            self.__swf
        )
        text_field.characterID = character_id
        text_field.bounds = SwfTestBuilder.__get_class("types.RECT")(0, 2000, 0, 400)
        text_field.hasText = True
        text_field.initialText = text
        self.__swf.addTag(text_field)

        return self

    def add_class_script(self, sprite_id: int, bytecode: bytes) -> Self:
        """
        Adds a class script (`DoInitAction`) to a sprite.

        Args:
            sprite_id (int): Id of the sprite.
            bytecode (bytes): ActionScript bytecode, for example bytes 07 00 (stop).

        Returns:
            Self: This builder.
        """

        script: jpype.JObject = SwfTestBuilder.__get_class("tags.DoInitActionTag")(
            self.__swf
        )
        script.spriteId = sprite_id
        script.setActionBytes(bytecode)
        self.__swf.addTag(script)

        return self

    def place(self, depth: int, character_id: int, name: Optional[str] = None) -> Self:
        """
        Places a character on the root timeline.

        Args:
            depth (int): Depth of the placement.
            character_id (int): Id of the placed character.
            name (Optional[str], optional): Instance name. Defaults to None.

        Returns:
            Self: This builder.
        """

        self.__root_placements.append((depth, character_id, name))

        return self

    def export(self, name: str, character_id: int) -> Self:
        """
        Exports a character.

        Args:
            name (str): Export (linkage) name.
            character_id (int): Id of the exported character.

        Returns:
            Self: This builder.
        """

        self.__exports[name] = character_id

        return self

    def build(self) -> SwfDocument:
        """
        Writes the exports and the root timeline and loads the written file.

        Returns:
            SwfDocument: The loaded file.
        """

        if self.__exports:
            export_tag: jpype.JObject = SwfTestBuilder.__get_class(
                "tags.ExportAssetsTag"
            )(self.__swf)
            for name, character_id in self.__exports.items():
                export_tag.tags.add(jpype.JInt(character_id))
                export_tag.names.add(name)
            self.__swf.addTag(export_tag)

        for depth, character_id, name in self.__root_placements:
            self.__swf.addTag(self.__create_placement(depth, character_id, name))
        self.__swf.addTag(SwfTestBuilder.__get_class("tags.ShowFrameTag")(self.__swf))

        output_stream: jpype.JObject = jpype.JClass("java.io.ByteArrayOutputStream")()
        self.__swf.saveTo(output_stream)

        return SwfDocument.from_bytes(bytes(output_stream.toByteArray()))

    def __create_placement(
        self,
        depth: int,
        character_id: int,
        name: Optional[str],
        position: Optional[tuple[int, int]] = None,
    ) -> jpype.JObject:
        """
        Creates a tag that places a character.

        Args:
            depth (int): Depth of the placement.
            character_id (int): Id of the placed character.
            name (Optional[str]): Instance name.
            position (Optional[tuple[int, int]], optional):
                Position in twips. Defaults to None.

        Returns:
            jpype.JObject: The tag (`com.jpexs.decompiler.flash.tags.PlaceObject2Tag`).
        """

        matrix: Optional[jpype.JObject] = None
        if position is not None:
            position_matrix: jpype.JObject = SwfTestBuilder.__get_class("types.MATRIX")()
            position_matrix.translateX, position_matrix.translateY = position
            matrix = position_matrix

        # Arguments: move, depth, character, matrix, color transform, ratio, name, clip
        # depth and clip actions; -1 leaves ratio and clip depth out.
        return SwfTestBuilder.__get_class("tags.PlaceObject2Tag")(
            self.__swf, False, depth, character_id, matrix, None, -1, name, -1, None
        )

    @staticmethod
    def __get_class(name: str) -> jpype.JClass:
        """
        Gets a class of FFDec's current library.

        Args:
            name (str): Name of the class relative to `com.jpexs.decompiler.flash`.

        Returns:
            jpype.JClass: The class.
        """

        return jpype.JClass(f"com.jpexs.decompiler.flash.{name}")
