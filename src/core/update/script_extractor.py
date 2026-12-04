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
    Decompiles the old and the new version of changed scripts for reports.
    """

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

        target_id: Optional[int] = (
            SwfDocument.ROOT_ID
            if key.character_id == SwfDocument.ROOT_ID
            else self.__mapping.get_target(key.character_id)
        )

        if key.kind == ElementKind.ClassScript:
            return (
                ScriptExtractor.__decompile_class(self.__source, key.character_id),
                ScriptExtractor.__decompile_class(self.__target, target_id),
            )

        if key.kind == ElementKind.FrameScript and key.frame is not None:
            return (
                ScriptExtractor.__decompile_frame(
                    self.__source, key.character_id, key.frame
                ),
                ScriptExtractor.__decompile_frame(self.__target, target_id, key.frame),
            )

        raise ValueError(f"Element {key} is no script.")

    @staticmethod
    def __decompile_class(
        document: SwfDocument, sprite_id: Optional[int]
    ) -> Optional[str]:
        """
        Args:
            document (SwfDocument): A file.
            sprite_id (Optional[int]): Id of a sprite of the file, if any.

        Returns:
            Optional[str]: Source code of the sprite's class script, if any.
        """

        if sprite_id is None:
            return None

        script_tag: Optional[jpype.JObject] = document.class_scripts.get(sprite_id)
        if script_tag is None:
            return None

        return SwfDocument.decompile(script_tag)

    @staticmethod
    def __decompile_frame(
        document: SwfDocument, timeline_id: Optional[int], frame: int
    ) -> Optional[str]:
        """
        Args:
            document (SwfDocument): A file.
            timeline_id (Optional[int]): Id of a timeline of the file, if any.
            frame (int): Frame of the timeline, starting at 1.

        Returns:
            Optional[str]: Source code of the frame's scripts, if any.
        """

        if timeline_id is None:
            return None

        frames: list[jpype.JObject] = list(
            document.get_timeline(timeline_id).getFrames()
        )
        if frame > len(frames) or frames[frame - 1].actions.isEmpty():
            return None

        return "\n".join(
            SwfDocument.decompile(action) for action in frames[frame - 1].actions
        )
