"""
Copyright (c) Modding Forge
"""

from typing import Optional

from core.swf.structure_signature import StructureSignature
from core.swf.swf_document import SwfDocument
from core.update.element.change_kind import ChangeKind
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind
from core.update.element.swf_diff import SwfDiff


class RestyledGraphics:
    """
    Knows which graphics of the old version a side replaced: shapes and bitmaps, and the
    sprites that show nothing else. Colors and sizes a side gives such a graphic are
    tuned to its own art and do not fit the art of the other side.
    """

    GRAPHIC_KINDS: frozenset[str] = frozenset(
        {StructureSignature.SHAPE_KIND, StructureSignature.BITMAP_KIND}
    )
    """Kinds of characters that are graphics."""

    CHARACTER_FIELD: str = "character"
    """Field of slots with the placed character."""

    __base: SwfDocument
    __reskin: set[int]
    __update: set[int]
    __graphics: dict[int, bool]

    def __init__(
        self, base: SwfDocument, update_diff: SwfDiff, reskin_diff: SwfDiff
    ) -> None:
        """
        Args:
            base (SwfDocument): Old version of the file.
            update_diff (SwfDiff): Changes from the old to the new version.
            reskin_diff (SwfDiff): Changes from the old version to the reskin.
        """

        self.__base = base
        self.__graphics = {}
        self.__reskin = self.__find_restyled(reskin_diff)
        self.__update = self.__find_restyled(update_diff)

    def is_reskins(self, key: ElementKey) -> bool:
        """
        Args:
            key (ElementKey): Address of a slot or an attachment.

        Returns:
            bool: Whether it shows a graphic the reskin replaced.
        """

        return self.__get_character(key) in self.__reskin

    def is_both(self, key: ElementKey) -> bool:
        """
        Args:
            key (ElementKey): Address of a slot or an attachment.

        Returns:
            bool: Whether it shows a graphic that both sides replaced.
        """

        return self.is_reskins(key) and self.__get_character(key) in self.__update

    def __get_character(self, key: ElementKey) -> Optional[int]:
        """
        Args:
            key (ElementKey): Address of a slot or an attachment.

        Returns:
            Optional[int]: The character it belongs to in the old version, if any.
        """

        if key.kind != ElementKind.Slot:
            return key.character_id

        character_id: Optional[int] = None
        for placement in self.__base.get_placements(key.character_id):
            if placement.depth == key.depth and placement.frame <= (key.frame or 1):
                character_id = placement.character_id

        return character_id

    def __find_restyled(self, diff: SwfDiff) -> set[int]:
        """
        Args:
            diff (SwfDiff): Changes of a side.

        Returns:
            set[int]: Graphics of the old version the side replaced, directly or in a
                sprite that only shows graphics.
        """

        changed: set[int] = {
            change.key.character_id
            for change in diff.changes
            if (
                change.key.kind == ElementKind.Character
                and change.kind == ChangeKind.Changed
            )
            or (
                change.key.kind == ElementKind.Slot
                and RestyledGraphics.CHARACTER_FIELD in change.fields
            )
        }

        return {
            character_id
            for character_id in self.__base.character_ids
            if self.__is_graphic(character_id)
            and self.__contains(character_id, changed, set())
        }

    def __is_graphic(self, character_id: int) -> bool:
        """
        Args:
            character_id (int): Id of a character of the old version.

        Returns:
            bool: Whether it is a graphic or a sprite that only shows graphics.
        """

        if character_id not in self.__graphics:
            # Protects against sprites that contain themselves.
            self.__graphics[character_id] = False
            if not self.__base.has_definition(character_id):
                return False

            if self.__base.is_timeline(character_id):
                children: list[int] = self.__base.get_references(character_id)
                self.__graphics[character_id] = bool(children) and all(
                    self.__is_graphic(child_id) for child_id in children
                )
            else:
                self.__graphics[character_id] = (
                    StructureSignature.get_kind(self.__base.get_type(character_id))
                    in RestyledGraphics.GRAPHIC_KINDS
                )

        return self.__graphics[character_id]

    def __contains(self, character_id: int, changed: set[int], seen: set[int]) -> bool:
        """
        Args:
            character_id (int): Id of a character of the old version.
            changed (set[int]): Ids of changed characters.
            seen (set[int]): Characters checked already; changed in place.

        Returns:
            bool: Whether the character or one it uses changed.
        """

        if character_id in changed:
            return True

        if character_id in seen or not self.__base.has_definition(character_id):
            return False

        seen.add(character_id)

        return any(
            self.__contains(child_id, changed, seen)
            for child_id in self.__base.get_references(character_id)
        )
