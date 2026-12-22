"""
Copyright (c) Modding Forge
"""

from typing import Optional

from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange
from core.update.element.swf_diff import SwfDiff

from .conflict_choice import ConflictChoice


class Ownership:
    """
    Knows whom a part of a file belongs to: the look (graphics, colors, fonts, places)
    to the reskin, everything the mod's scripts rely on (scripts, names, frame labels)
    to the mod.
    """

    TEXT_STYLE_FIELDS: frozenset[str] = frozenset(
        {
            "align",
            "border",
            "bounds",
            "fontClass",
            "fontHeight",
            "fontId",
            "hasFont",
            "hasFontClass",
            "hasLayout",
            "hasTextColor",
            "indent",
            "leading",
            "leftMargin",
            "rightMargin",
            "textColor",
            "useOutlines",
        }
    )
    """Properties of text fields that only affect their look."""

    TEXT_VARIABLE_FIELD: str = "variableName"
    """Property of text fields that binds them to a variable of the scripts."""

    SLOT_NAME_FIELD: str = "name"
    """Field of slots with the instance name the scripts use."""

    HEADER_VERSION: str = "version"
    """Header property with the version of the file format."""

    HEADER_BACKGROUND: str = "background"
    """Header property with the background color."""

    __needed_names: frozenset[str]

    def __init__(self, needed_names: frozenset[str] = frozenset()) -> None:
        """
        Args:
            needed_names (frozenset[str], optional):
                Names the scripts of the new version started to use. Instances with
                them must exist, even if the reskin removed them. Defaults to none.
        """

        self.__needed_names = needed_names

    def get_winner(
        self, update: ElementChange, reskin: ElementChange, field: Optional[str]
    ) -> ConflictChoice:
        """
        Decides who wins when update and reskin changed the same differently.

        Args:
            update (ElementChange): The update's change of the element.
            reskin (ElementChange): The reskin's change of the element.
            field (Optional[str]): The conflicting field; None for the whole element.

        Returns:
            ConflictChoice: The side the element belongs to.
        """

        kind: ElementKind = update.key.kind
        belongs_to_reskin: bool
        if field is None:
            # An instance the reskin removed stays removed, unless scripts need it now.
            belongs_to_reskin = (
                kind == ElementKind.Slot
                and update.kind == ChangeKind.Changed
                and reskin.kind == ChangeKind.Removed
                and not self.__is_needed(reskin)
            )
        elif kind == ElementKind.Slot:
            belongs_to_reskin = field != Ownership.SLOT_NAME_FIELD
        elif kind == ElementKind.Text:
            belongs_to_reskin = field in Ownership.TEXT_STYLE_FIELDS
        elif kind == ElementKind.Header:
            belongs_to_reskin = update.key.name == Ownership.HEADER_BACKGROUND
        else:
            belongs_to_reskin = kind in (
                ElementKind.Character,
                ElementKind.Attachment,
                ElementKind.Export,
                ElementKind.Import,
            )

        return ConflictChoice.Reskin if belongs_to_reskin else ConflictChoice.Update

    def allows(self, reskin: ElementChange, field: Optional[str]) -> bool:
        """
        Decides whether a change of the reskin that the update does not touch is taken
        over. Changes that would take something from the mod's scripts are not.

        Args:
            reskin (ElementChange): The reskin's change.
            field (Optional[str]): The changed field; None for the whole element.

        Returns:
            bool: Whether the change is taken over.
        """

        kind: ElementKind = reskin.key.kind
        if kind == ElementKind.Slot:
            takes_name: bool = (
                field == Ownership.SLOT_NAME_FIELD or reskin.kind == ChangeKind.Removed
            )
            return not takes_name or not self.__is_needed(reskin)

        if kind == ElementKind.Text:
            return field != Ownership.TEXT_VARIABLE_FIELD

        if kind == ElementKind.Header:
            return reskin.key.name != Ownership.HEADER_VERSION

        if kind in (ElementKind.FrameCount, ElementKind.Attachment):
            return True

        if kind == ElementKind.FrameLabel:
            return reskin.kind == ChangeKind.Added

        return reskin.kind != ChangeKind.Removed

    @staticmethod
    def find_lost_names(reskin_diff: SwfDiff) -> dict[ElementKey, str]:
        """
        Args:
            reskin_diff (SwfDiff): Changes from the old version to the reskin.

        Returns:
            dict[ElementKey, str]: Slots whose instance the reskin removed or renamed
                mapped to its name.
        """

        names: dict[ElementKey, str] = {}
        for change in reskin_diff.get_changes(ElementKind.Slot):
            name: Optional[FieldChange] = change.fields.get(Ownership.SLOT_NAME_FIELD)
            if change.kind != ChangeKind.Added and name is not None and name.before:
                names[change.key] = name.before

        return names

    def __is_needed(self, change: ElementChange) -> bool:
        """
        Args:
            change (ElementChange): The reskin's change of a slot.

        Returns:
            bool: Whether scripts need the instance name the slot had.
        """

        name: Optional[FieldChange] = change.fields.get(Ownership.SLOT_NAME_FIELD)

        return name is not None and name.before in self.__needed_names
