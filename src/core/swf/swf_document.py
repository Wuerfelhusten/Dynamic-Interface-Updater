"""
Copyright (c) Modding Forge
"""

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Self

import jpype

from core.java.java_runtime import JavaRuntime

from .java_value_formatter import JavaValueFormatter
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

    MAX_CHARACTER_ID: int = 65535
    """Largest character id an SWF file can hold."""

    log: logging.Logger = logging.getLogger("SwfDocument")

    __swf: jpype.JObject
    __characters: dict[int, jpype.JObject]
    __exports: dict[str, int]
    __imports: dict[str, int]
    __references: dict[int, list[int]]
    __class_scripts: dict[int, jpype.JObject]
    __attachments: dict[int, dict[str, jpype.JObject]]
    __imported_from: dict[str, str]

    def __init__(self, swf: jpype.JObject) -> None:
        """
        Args:
            swf (jpype.JObject): The loaded SWF (`com.jpexs.decompiler.flash.SWF`).
        """

        self.__swf = swf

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
    def definition_order(self) -> list[int]:
        """Ids of the defined characters in the order of their definitions."""

        return list(self.__characters)

    @property
    def missing_ids(self) -> set[int]:
        """
        Ids that are used but belong to no character, for example because a character
        was deleted in FFDec while a sprite still places it. Flash shows nothing there.
        """

        used: set[int] = {
            placement.character_id
            for placement in self.get_placements(SwfDocument.ROOT_ID)
        }
        for character_id in self.__characters:
            used.update(self.get_references(character_id))

        return used - set(self.character_ids)

    @property
    def exports(self) -> dict[str, int]:
        """Export (linkage) names mapped to the ids of the exported characters."""

        return dict(self.__exports)

    @property
    def imports(self) -> dict[str, int]:
        """Import names mapped to the ids of the imported characters."""

        return dict(self.__imports)

    @property
    def import_urls(self) -> dict[str, str]:
        """Import names mapped to the URL of the file they are imported from."""

        return dict(self.__imported_from)

    @property
    def class_scripts(self) -> dict[int, jpype.JObject]:
        """
        Ids of sprites mapped to their class scripts (`DoInitAction` tags), which define
        and register ActionScript 2 classes.
        """

        return dict(self.__class_scripts)

    @property
    def scripts(self) -> list[jpype.JObject]:
        """The class scripts and the frame scripts of all timelines."""

        script_class: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.DoActionTag"
        )
        tags: list[jpype.JObject] = list(self.__swf.getTags())
        for character_id in self.__characters:
            if self.is_timeline(character_id):
                tags.extend(self.__characters[character_id].getTags())

        return [
            *self.__class_scripts.values(),
            *(tag for tag in tags if script_class.class_.isInstance(tag)),
        ]

    @property
    def header(self) -> dict[str, str]:
        """Properties of the file: version, frame rate, stage size and background."""

        background: str = ""
        for tag in self.__swf.getTags():
            if str(tag.getTagName()) == "SetBackgroundColor":
                background = str(tag.backgroundColor.toHexRGB())
                break

        return {
            "version": str(self.__swf.version),
            "frame_rate": str(self.__swf.frameRate),
            "stage": JavaValueFormatter.format(self.__swf.displayRect),
            "background": background,
        }

    def renumber_characters(self, ids: Mapping[int, int]) -> None:
        """
        Changes the ids of characters together with every reference to them. Goes over
        unused ids, so that ids may be swapped.

        Args:
            ids (Mapping[int, int]): Current ids of characters mapped to their new ids.

        Raises:
            KeyError: When a character does not exist.
            ValueError:
                When two characters would get the same id or not enough ids are free.
        """

        changed: dict[int, int] = {
            character_id: new_id
            for character_id, new_id in ids.items()
            if character_id != new_id
        }
        if not changed:
            return

        existing: set[int] = set(self.character_ids)
        missing: set[int] = set(changed) - existing
        if missing:
            raise KeyError(f"Characters {sorted(missing)} do not exist.")

        final_ids: list[int] = [
            *changed.values(),
            *(character_id for character_id in existing if character_id not in changed),
        ]
        if len(set(final_ids)) != len(final_ids):
            raise ValueError("Several characters would get the same id.")

        # A missing character must not appear because its id gets used.
        missing_ids: set[int] = self.missing_ids
        exposed: list[int] = sorted(missing_ids & set(changed.values()))
        used: set[int] = existing | missing_ids | set(changed.values())
        free_ids: list[int] = [
            free_id
            for free_id in range(1, SwfDocument.MAX_CHARACTER_ID + 1)
            if free_id not in used
        ][: len(changed) + len(exposed)]
        if len(free_ids) < len(changed) + len(exposed):
            raise ValueError("Not enough free character ids to renumber the characters.")

        for missing_id, free_id in zip(exposed, reversed(free_ids)):
            self.__replace_character(missing_id, free_id)
        for character_id, free_id in zip(changed, free_ids):
            self.__replace_character(character_id, free_id)
        for new_id, free_id in zip(changed.values(), free_ids):
            self.__replace_character(free_id, new_id)

        self.__swf.assignExportNamesToSymbols()
        self.__swf.assignClassesToSymbols()
        self.__swf.updateCharacters()
        self.__swf.computeDependentCharacters()
        self.__index_tags()

    def __replace_character(self, character_id: int, new_id: int) -> None:
        """
        Changes the id of a character in all tags, its imports included.

        Args:
            character_id (int): Current id of the character.
            new_id (int): New id of the character, not used by another character.
        """

        # FFDec changes definitions and references, but not the ids of imports.
        self.__swf.replaceCharacter(character_id, new_id)
        for tag in self.__swf.getTags():
            if not str(tag.getTagName()).startswith("ImportAssets"):
                continue

            for index in range(int(tag.tags.size())):
                if int(tag.tags.get(index)) == character_id:
                    tag.tags.set(index, jpype.JInt(new_id))
                    tag.setModified(True)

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

    def get_attachments(self, character_id: int) -> dict[str, jpype.JObject]:
        """
        Gets the tags that add properties to a character, for example its scaling grid
        or the text settings of a font.

        Args:
            character_id (int): Id of the character.

        Returns:
            dict[str, jpype.JObject]: Tag names mapped to the tags.
        """

        return dict(self.__attachments.get(character_id, {}))

    def get_timeline(self, timeline_id: int) -> jpype.JObject:
        """
        Gets FFDec's model of a timeline with the display list of every frame.

        Args:
            timeline_id (int): Id of the root timeline or a sprite.

        Raises:
            KeyError: When the timeline does not exist.

        Returns:
            jpype.JObject: The timeline (`com.jpexs.decompiler.flash.timeline.Timeline`).
        """

        if timeline_id == SwfDocument.ROOT_ID:
            return self.__swf.getTimeline()

        return self.get_tag(timeline_id).getTimeline()

    @staticmethod
    def get_action_bytes(script_tag: jpype.JObject) -> bytes:
        """
        Gets the bytecode of a script tag (`DoAction` or `DoInitAction`).

        Args:
            script_tag (jpype.JObject): The script tag.

        Returns:
            bytes: The bytecode.
        """

        return bytes(script_tag.getActionBytes().getRangeData())

    @staticmethod
    def decompile(script_tag: jpype.JObject) -> str:
        """
        Decompiles a script tag (`DoAction` or `DoInitAction`) to ActionScript 2.

        Args:
            script_tag (jpype.JObject): The script tag.

        Returns:
            str: The source code.
        """

        writer: jpype.JObject = jpype.JClass(
            "com.jpexs.decompiler.flash.helpers.HighlightedTextWriter"
        )(jpype.JClass("com.jpexs.decompiler.flash.helpers.CodeFormatting")(), False)
        script_tag.getActionScriptSource(writer, script_tag.getActions())

        return str(writer.toString())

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

        self.__characters = {}
        self.__exports = {}
        self.__imports = {}
        self.__references = {}
        self.__class_scripts = {}
        self.__attachments = {}
        self.__imported_from = {}

        character_tag_class: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.CharacterTag"
        )
        character_id_tag_class: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.CharacterIdTag"
        )
        place_object_class: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.PlaceObjectTypeTag"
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
                    self.__imported_from[str(name)] = str(tag.url)

            elif tag_name == "DoInitAction":
                self.__class_scripts[int(tag.spriteId)] = tag

            # Other tags with a character id (scaling grids, font names …) belong to
            # that character; placements belong to the timeline instead.
            elif character_id_tag_class.class_.isInstance(
                tag
            ) and not place_object_class.class_.isInstance(tag):
                self.__attachments.setdefault(int(tag.getCharacterId()), {})[
                    tag_name
                ] = tag
