"""
Copyright (c) Modding Forge
"""

from typing import Optional, Self

import jpype

from core.swf.java_value_formatter import JavaValueFormatter


class SlotState:
    """
    State of a depth of a timeline in a frame, as FFDec's display list has it, with the
    placed character as id of the file being written.
    """

    FIELDS: dict[str, str] = {
        "matrix": "matrix",
        "color_transform": "colorTransForm",
        "name": "instanceName",
        "filters": "filters",
        "blend_mode": "blendMode",
        "clip_depth": "clipDepth",
        "ratio": "ratio",
        "cache_as_bitmap": "cacheAsBitmap",
        "class": "className",
    }
    """Fields besides the character mapped to the fields of FFDec's `DepthState`."""

    CHARACTER: str = "character"
    """Name of the field with the placed character."""

    character_id: int
    """Id of the placed character in the file being written."""

    values: dict[str, object]
    """Fields mapped to their values (FFDec objects, numbers, texts or None)."""

    new_instance: bool
    """Whether the character is placed anew in this frame, restarting its instance."""

    origin: Optional[jpype.JObject]
    """Tag that placed the instance, kept for properties like clip actions."""

    def __init__(
        self,
        character_id: int,
        values: dict[str, object],
        new_instance: bool,
        origin: Optional[jpype.JObject],
    ) -> None:
        """
        Args:
            character_id (int): Id of the placed character in the file being written.
            values (dict[str, object]): Fields mapped to their values.
            new_instance (bool): Whether the character is placed anew in this frame.
            origin (Optional[jpype.JObject]): Tag that placed the instance, if known.
        """

        self.character_id = character_id
        self.values = values
        self.new_instance = new_instance
        self.origin = origin

    @classmethod
    def from_depth_state(
        cls, state: jpype.JObject, character_id: int, origin: Optional[jpype.JObject]
    ) -> Self:
        """
        Reads the state of a depth from FFDec's display list.

        Args:
            state (jpype.JObject): The state (`DepthState`).
            character_id (int): Id of the placed character in the file being written.
            origin (Optional[jpype.JObject]):
                Tag that placed the instance in an earlier frame; ignored if the
                character is placed anew in this frame.

        Returns:
            Self: The state.
        """

        new_instance: bool = int(state.time) == 0
        values: dict[str, object] = {
            name: JavaValueFormatter.get_field(state, field)
            for name, field in SlotState.FIELDS.items()
        }

        return cls(
            character_id,
            values,
            new_instance,
            state.placeObjectTag if new_instance else origin,
        )

    def with_character(self, character_id: int, new_instance: bool) -> "SlotState":
        """
        Args:
            character_id (int): Id of another character in the file being written.
            new_instance (bool):
                Whether the character is placed anew in this frame; otherwise the
                instance of the previous frame goes on playing.

        Returns:
            SlotState: A copy of this state with the character changed.
        """

        return SlotState(character_id, dict(self.values), new_instance, None)

    def with_value(self, name: str, value: object) -> "SlotState":
        """
        Args:
            name (str): Name of a field besides the character.
            value (object): New value of the field.

        Returns:
            SlotState: A copy of this state with the field changed.
        """

        values: dict[str, object] = dict(self.values)
        values[name] = value

        return SlotState(self.character_id, values, self.new_instance, self.origin)

    def get_value(self, name: str) -> object:
        """
        Args:
            name (str): Name of a field, including the character.

        Returns:
            object: Value of the field; the id for the character.
        """

        if name == SlotState.CHARACTER:
            return self.character_id

        return self.values.get(name)

    def get_changed_fields(self, previous: "SlotState") -> list[str]:
        """
        Args:
            previous (SlotState): State of the same instance in the previous frame.

        Returns:
            list[str]: Fields (without the character) whose values differ.
        """

        return [
            name
            for name in SlotState.FIELDS
            if JavaValueFormatter.format(self.values.get(name))
            != JavaValueFormatter.format(previous.values.get(name))
        ]

    def equals(self, other: Optional["SlotState"]) -> bool:
        """
        Args:
            other (Optional[SlotState]): Another state, None for an empty depth.

        Returns:
            bool: Whether both states are equal, including instance boundaries.
        """

        return (
            other is not None
            and self.character_id == other.character_id
            and self.new_instance == other.new_instance
            and not self.get_changed_fields(other)
        )
