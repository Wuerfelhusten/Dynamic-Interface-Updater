"""
Copyright (c) Modding Forge
"""

from typing import Optional

import jpype

from core.swf.character_mapping import CharacterMapping
from core.swf.swf_document import SwfDocument
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind


class ScriptExtractor:
    """
    Finds and decompiles the old and the new version of changed scripts.
    """

    SCRIPT_KINDS: frozenset[ElementKind] = frozenset(
        {ElementKind.ClassScript, ElementKind.FrameScript}
    )
    """Element kinds that are scripts."""

    __source: SwfDocument
    __target: SwfDocument
    __mapping: CharacterMapping

    def __init__(
        self, source: SwfDocument, target: SwfDocument, mapping: CharacterMapping
    ) -> None:
        """
        Args:
            source (SwfDocument): Old file.
            target (SwfDocument): New file.
            mapping (CharacterMapping): Characters of the old file mapped to the new.
        """

        self.__source = source
        self.__target = target
        self.__mapping = mapping

    def extract(self, key: ElementKey) -> tuple[Optional[str], Optional[str]]:
        """
        Decompiles both versions of a class or frame script.

        Args:
            key (ElementKey): Address of the script in the old file.

        Raises:
            ValueError: When the element is no script.

        Returns:
            tuple[Optional[str], Optional[str]]:
                Old and new source code; None where the script does not exist.
        """

        source_tags, target_tags = self.get_tags(key)

        return (
            ScriptExtractor.__decompile(source_tags),
            ScriptExtractor.__decompile(target_tags),
        )

    def get_tags(
        self, key: ElementKey
    ) -> tuple[list[jpype.JObject], list[jpype.JObject]]:
        """
        Gets the tags of both versions of a class or frame script.

        Args:
            key (ElementKey): Address of the script in the old file.

        Raises:
            ValueError: When the element is no script.

        Returns:
            tuple[list[jpype.JObject], list[jpype.JObject]]:
                Old and new script tags; a frame can have several.
        """

        if key.kind not in ScriptExtractor.SCRIPT_KINDS:
            raise ValueError(f"Element {key} is no script.")

        target_id: Optional[int] = (
            SwfDocument.ROOT_ID
            if key.character_id == SwfDocument.ROOT_ID
            else self.__mapping.get_target(key.character_id)
        )

        return (
            ScriptExtractor.__find_tags(self.__source, key.character_id, key.frame),
            ScriptExtractor.__find_tags(self.__target, target_id, key.frame),
        )

    @staticmethod
    def __find_tags(
        document: SwfDocument, character_id: Optional[int], frame: Optional[int]
    ) -> list[jpype.JObject]:
        """
        Args:
            document (SwfDocument): A file.
            character_id (Optional[int]): Id of a sprite or timeline of the file, if any.
            frame (Optional[int]):
                Frame of the timeline, starting at 1; None for the class script.

        Returns:
            list[jpype.JObject]: The script tags.
        """

        if character_id is None:
            return []

        if frame is None:
            script_tag: Optional[jpype.JObject] = document.class_scripts.get(
                character_id
            )
            return [] if script_tag is None else [script_tag]

        frames: list[jpype.JObject] = list(
            document.get_timeline(character_id).getFrames()
        )

        return [] if frame > len(frames) else list(frames[frame - 1].actions)

    @staticmethod
    def __decompile(script_tags: list[jpype.JObject]) -> Optional[str]:
        """
        Args:
            script_tags (list[jpype.JObject]): Tags of a script.

        Returns:
            Optional[str]: Source code of the script, None without tags.
        """

        if not script_tags:
            return None

        return "\n".join(SwfDocument.decompile(tag) for tag in script_tags)
