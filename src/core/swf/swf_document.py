"""
Copyright (c) Modding Forge
"""

import logging
from pathlib import Path
from typing import Self

import jpype

from core.java.java_runtime import JavaRuntime

from .timeline_placement import TimelinePlacement


class SwfDocument:
    """
    SWF file loaded with FFDec's current library. Unchanged tags are saved with their
    original bytes, so saving only rewrites what was changed.
    """

    ROOT_ID: int = 0
    """Pseudo character id of the root timeline."""

    ROOT_TYPE: str = "Root"
    """Type name of the root timeline."""

    IMPORTED_TYPE: str = "ImportedCharacter"
    """Type name of characters imported from other SWF files."""

    SPRITE_TYPE: str = "DefineSprite"
    """Type name of sprites, the characters with an own timeline."""

    log: logging.Logger = logging.getLogger("SwfDocument")

    __swf: jpype.JObject
    __characters: dict[int, jpype.JObject]
    __exports: dict[str, int]
    __imports: dict[str, int]
    __references: dict[int, list[int]]

    def __init__(self, swf: jpype.JObject) -> None:
        """
        Args:
            swf (jpype.JObject): The loaded SWF (`com.jpexs.decompiler.flash.SWF`).
        """

        self.__swf = swf
        self.__characters = {}
        self.__exports = {}
        self.__imports = {}
        self.__references = {}

        self.__index_tags()

    @classmethod
    def from_bytes(cls, data: bytes) -> Self:
        """
        Loads an SWF file from its bytes. Starts the virtual machine if required.

        Args:
            data (bytes): Content of the SWF file.

        Returns:
            Self: The loaded document.
        """

        JavaRuntime.get().start()

        input_stream: jpype.JObject = jpype.JClass("java.io.ByteArrayInputStream")(data)
        swf: jpype.JObject = jpype.JClass("com.jpexs.decompiler.flash.SWF")(
            input_stream, False
        )

        return cls(swf)

    @classmethod
    def load(cls, path: Path) -> Self:
        """
        Loads an SWF file.

        Args:
            path (Path): Path to the SWF file.

        Returns:
            Self: The loaded document.
        """

        cls.log.debug(f"Loading '{path}'...")

        return cls.from_bytes(path.read_bytes())

    def to_bytes(self) -> bytes:
        """
        Returns:
            bytes: Content of the SWF file.
        """

        output_stream: jpype.JObject = jpype.JClass("java.io.ByteArrayOutputStream")()
        self.__swf.saveTo(output_stream)

        return bytes(output_stream.toByteArray())

    def save(self, path: Path) -> None:
        """
        Saves the SWF file.

        Args:
            path (Path): Path to save the SWF file to.
        """

        path.write_bytes(self.to_bytes())

    @property
    def swf(self) -> jpype.JObject:
        """The underlying SWF (`com.jpexs.decompiler.flash.SWF`)."""

        return self.__swf

    @property
    def character_ids(self) -> list[int]:
        """Ids of the defined and the imported characters, sorted."""

        return sorted(set(self.__characters) | set(self.__imports.values()))

    @property
    def exports(self) -> dict[str, int]:
        """Export (linkage) names mapped to the ids of the exported characters."""

        return dict(self.__exports)

    @property
    def imports(self) -> dict[str, int]:
        """Import names mapped to the ids of the imported characters."""

        return dict(self.__imports)

    def get_type(self, character_id: int) -> str:
        """
        Gets the type of a character: the name of its defining tag, or `ROOT_TYPE` and
        `IMPORTED_TYPE` for the root timeline and imported characters.

        Args:
            character_id (int): Id of the character.

        Raises:
            KeyError: When the character does not exist.

        Returns:
            str: Type of the character.
        """

        if character_id == SwfDocument.ROOT_ID:
            return SwfDocument.ROOT_TYPE

        if character_id in self.__characters:
            return str(self.__characters[character_id].getTagName())

        if character_id in self.__imports.values():
            return SwfDocument.IMPORTED_TYPE

        raise KeyError(f"Character {character_id} does not exist.")

    def get_tag(self, character_id: int) -> jpype.JObject:
        """
        Gets the tag that defines a character.

        Args:
            character_id (int): Id of the character.

        Raises:
            KeyError: When the file does not define the character.

        Returns:
            jpype.JObject: The defining tag (`com.jpexs...CharacterTag`).
        """

        return self.__characters[character_id]

    def has_definition(self, character_id: int) -> bool:
        """
        Args:
            character_id (int): Id of the character.

        Returns:
            bool: Whether the file defines the character (instead of importing it).
        """

        return character_id in self.__characters

    def is_timeline(self, character_id: int) -> bool:
        """
        Args:
            character_id (int): Id of the character.

        Returns:
            bool: Whether the character has a timeline (the root or a sprite).
        """

        return (
            character_id == SwfDocument.ROOT_ID
            or self.get_type(character_id) == SwfDocument.SPRITE_TYPE
        )

    def get_references(self, character_id: int) -> list[int]:
        """
        Gets the characters a character uses directly, for example the characters a
        sprite places or the font of a text.

        Args:
            character_id (int): Id of a defined character.

        Raises:
            KeyError: When the file does not define the character.

        Returns:
            list[int]: Ids of the used characters, sorted.
        """

        if character_id not in self.__references:
            tag: jpype.JObject = self.get_tag(character_id)
            needed_ids: jpype.JObject = jpype.JClass("java.util.HashSet")()
            tag.getNeededCharacters(
                needed_ids, jpype.JClass("java.util.HashSet")(), self.__swf
            )
            self.__references[character_id] = sorted(
                int(needed_id)
                for needed_id in needed_ids
                if int(needed_id) != character_id
            )

        return list(self.__references[character_id])

    def get_content(self, character_id: int) -> bytes:
        """
        Gets the original content of a character's defining tag without its own id,
        which is equal for equal characters regardless of their ids.

        Args:
            character_id (int): Id of a defined character.

        Raises:
            KeyError: When the file does not define the character.

        Returns:
            bytes: The content.
        """

        # Defining tags start with the id of their character.
        return bytes(self.get_tag(character_id).getOriginalData())[2:]

    def get_placements(self, timeline_id: int) -> list[TimelinePlacement]:
        """
        Gets the placements of characters on a timeline, the first placement for every
        frame and depth.

        Args:
            timeline_id (int): Id of the root timeline or a sprite.

        Raises:
            KeyError: When the timeline does not exist.

        Returns:
            list[TimelinePlacement]: The placements in the order of the timeline.
        """

        tags: jpype.JObject
        if timeline_id == SwfDocument.ROOT_ID:
            tags = self.__swf.getTags()
        else:
            tags = self.get_tag(timeline_id).getTags()

        place_object_class: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.PlaceObjectTypeTag"
        )

        placements: list[TimelinePlacement] = []
        slots: set[tuple[int, int]] = set()
        frame: int = 1
        for tag in tags:
            if str(tag.getTagName()) == "ShowFrame":
                frame += 1
                continue

            if not place_object_class.class_.isInstance(tag):
                continue

            character_id: int = int(tag.getCharacterId())
            slot: tuple[int, int] = (frame, int(tag.getDepth()))
            # Moves of placed characters have no character.
            if character_id <= 0 or slot in slots:
                continue

            slots.add(slot)
            instance_name: jpype.JObject = tag.getInstanceName()
            placements.append(
                TimelinePlacement(
                    frame=frame,
                    depth=slot[1],
                    character_id=character_id,
                    instance_name=None if instance_name is None else str(instance_name),
                )
            )

        return placements

    def __index_tags(self) -> None:
        """
        Indexes the defined characters, the exports and the imports of the file.
        """

        character_tag_class: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.CharacterTag"
        )

        for tag in self.__swf.getTags():
            tag_name: str = str(tag.getTagName())

            if character_tag_class.class_.isInstance(tag):
                self.__characters[int(tag.getCharacterId())] = tag

            elif tag_name == "ExportAssets":
                for character_id, name in zip(tag.tags, tag.names):
                    self.__exports[str(name)] = int(character_id)

            elif tag_name.startswith("ImportAssets"):
                for character_id, name in zip(tag.tags, tag.names):
                    self.__imports[str(name)] = int(character_id)
