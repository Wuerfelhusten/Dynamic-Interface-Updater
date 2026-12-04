"""
Copyright (c) Modding Forge
"""

from collections import Counter
from typing import Optional

import jpype

from core.swf.java_value_formatter import JavaValueFormatter
from core.swf.swf_document import SwfDocument

from .change_kind import ChangeKind
from .diff_context import DiffContext
from .element_change import ElementChange
from .element_key import ElementKey
from .element_kind import ElementKind
from .field_change import FieldChange


class TimelineDiffer:
    """
    Compares the timelines of matched sprites and the root timeline semantically: by
    the display list of every frame as FFDec builds it from the placement tags, so that
    equal results of different placement tags (Flash and FFDec write them differently)
    are equal. Slots of a frame are paired by unique instance names first, then by depth.
    """

    FORMATTED_SLOT_FIELDS: dict[str, str] = {
        "matrix": "matrix",
        "color_transform": "colorTransForm",
        "filters": "filters",
        "blend_mode": "blendMode",
        "clip_depth": "clipDepth",
        "ratio": "ratio",
        "cache_as_bitmap": "cacheAsBitmap",
        "class": "className",
    }
    """Compared fields of a slot mapped to the fields of FFDec's `DepthState`."""

    ADDED_SLOT: str = "added"
    """
    Name in the address of added slots, which are addressed by their depth in the
    target file; it tells them apart from a slot of the source that moved away from
    that depth.
    """

    __context: DiffContext

    def __init__(self, context: DiffContext) -> None:
        """
        Args:
            context (DiffContext): Files of the comparison.
        """

        self.__context = context

    def diff(self) -> list[ElementChange]:
        """
        Compares the timelines of all matched timelines.

        Returns:
            list[ElementChange]: The changes.
        """

        pairs: list[tuple[int, int]] = [(SwfDocument.ROOT_ID, SwfDocument.ROOT_ID)]
        pairs.extend(sorted(self.__context.mapping.pairs.items()))

        changes: list[ElementChange] = []
        for source_id, target_id in pairs:
            if self.__is_defined_timeline(
                self.__context.source, source_id
            ) and self.__is_defined_timeline(self.__context.target, target_id):
                changes.extend(self.__diff_timeline(source_id, target_id))

        return changes

    def __diff_timeline(self, source_id: int, target_id: int) -> list[ElementChange]:
        """
        Compares two matched timelines frame by frame.

        Args:
            source_id (int): Id of the source timeline.
            target_id (int): Id of the target timeline.

        Returns:
            list[ElementChange]: The changes.
        """

        source_frames: list[jpype.JObject] = list(
            self.__context.source.get_timeline(source_id).getFrames()
        )
        target_frames: list[jpype.JObject] = list(
            self.__context.target.get_timeline(target_id).getFrames()
        )
        label: str = self.__context.source_labeler.get_label(source_id)

        changes: list[ElementChange] = []
        if len(source_frames) != len(target_frames):
            changes.append(
                ElementChange(
                    key=ElementKey(kind=ElementKind.FrameCount, character_id=source_id),
                    kind=ChangeKind.Changed,
                    label=label,
                    fields={
                        "frames": FieldChange(
                            before=str(len(source_frames)), after=str(len(target_frames))
                        )
                    },
                )
            )

        for index in range(max(len(source_frames), len(target_frames))):
            source_frame: Optional[jpype.JObject] = (
                source_frames[index] if index < len(source_frames) else None
            )
            target_frame: Optional[jpype.JObject] = (
                target_frames[index] if index < len(target_frames) else None
            )
            frame_label: str = f"{label} frame {index + 1}"

            changes.extend(
                self.__diff_slots(
                    source_id, index + 1, frame_label, source_frame, target_frame
                )
            )
            changes.extend(
                TimelineDiffer.__diff_frame_property(
                    ElementKey(
                        kind=ElementKind.FrameLabel,
                        character_id=source_id,
                        frame=index + 1,
                    ),
                    frame_label,
                    "labels",
                    TimelineDiffer.__get_labels(source_frame),
                    TimelineDiffer.__get_labels(target_frame),
                )
            )
            changes.extend(
                TimelineDiffer.__diff_frame_property(
                    ElementKey(
                        kind=ElementKind.FrameScript,
                        character_id=source_id,
                        frame=index + 1,
                    ),
                    frame_label,
                    "bytecode",
                    TimelineDiffer.__hash_actions(source_frame),
                    TimelineDiffer.__hash_actions(target_frame),
                )
            )

        return changes

    def __diff_slots(
        self,
        timeline_id: int,
        frame: int,
        frame_label: str,
        source_frame: Optional[jpype.JObject],
        target_frame: Optional[jpype.JObject],
    ) -> list[ElementChange]:
        """
        Compares the display lists of a frame of two matched timelines.

        Args:
            timeline_id (int): Id of the source timeline.
            frame (int): The frame, starting at 1.
            frame_label (str): Readable name of the frame.
            source_frame (Optional[jpype.JObject]): Frame of the source, if any.
            target_frame (Optional[jpype.JObject]): Frame of the target, if any.

        Returns:
            list[ElementChange]: The changes.
        """

        source_slots: dict[int, dict[str, str]] = self.__get_slots(source_frame, True)
        target_slots: dict[int, dict[str, str]] = self.__get_slots(target_frame, False)

        changes: list[ElementChange] = []
        for source_depth, target_depth in TimelineDiffer.__pair_slots(
            source_slots, target_slots
        ):
            before: dict[str, str] = (
                {} if source_depth is None else source_slots[source_depth]
            )
            after: dict[str, str] = (
                {} if target_depth is None else target_slots[target_depth]
            )
            fields: dict[str, FieldChange] = {
                name: FieldChange(before=before.get(name), after=after.get(name))
                for name in sorted(set(before) | set(after))
                if before.get(name) != after.get(name)
            }
            if not fields:
                continue

            depth: int = source_depth if source_depth is not None else target_depth or 0
            name: str = before.get("name") or after.get("name") or ""
            changes.append(
                ElementChange(
                    key=ElementKey(
                        kind=ElementKind.Slot,
                        character_id=timeline_id,
                        frame=frame,
                        depth=depth,
                        # An added slot may take the depth another slot left.
                        name=TimelineDiffer.ADDED_SLOT if source_depth is None else None,
                    ),
                    kind=TimelineDiffer.__get_slot_change_kind(
                        source_depth, target_depth
                    ),
                    label=f"{frame_label} depth {depth}"
                    + (f" ({name})" if name else ""),
                    fields=fields,
                )
            )

        return changes

    def __get_slots(
        self, frame: Optional[jpype.JObject], is_source: bool
    ) -> dict[int, dict[str, str]]:
        """
        Reads the display list of a frame.

        Args:
            frame (Optional[jpype.JObject]): The frame, if any.
            is_source (bool): Whether the frame belongs to the source file.

        Returns:
            dict[int, dict[str, str]]:
                Depths mapped to the formatted fields of their slots.
        """

        if frame is None:
            return {}

        slots: dict[int, dict[str, str]] = {}
        for depth in frame.layers.keySet():
            state: jpype.JObject = frame.layers.get(depth)
            character_id: int = int(state.characterId)
            instance_name: Optional[jpype.JObject] = state.instanceName

            values: dict[str, str] = {
                "character": (
                    str(character_id)
                    if is_source
                    else self.__context.get_target_reference(character_id)
                ),
                "depth": str(int(depth)),
                "name": "" if instance_name is None else str(instance_name),
            }
            for name, field in TimelineDiffer.FORMATTED_SLOT_FIELDS.items():
                values[name] = JavaValueFormatter.format(
                    JavaValueFormatter.get_field(state, field)
                )

            slots[int(depth)] = values

        return slots

    @staticmethod
    def __pair_slots(
        source_slots: dict[int, dict[str, str]], target_slots: dict[int, dict[str, str]]
    ) -> list[tuple[Optional[int], Optional[int]]]:
        """
        Pairs the slots of a frame: first by instance names that are unique in both
        frames, so that a moved instance stays paired, then by depth.

        Args:
            source_slots (dict[int, dict[str, str]]): Slots of the source frame.
            target_slots (dict[int, dict[str, str]]): Slots of the target frame.

        Returns:
            list[tuple[Optional[int], Optional[int]]]:
                Pairs of source and target depth; None for an unpaired side.
        """

        source_names: Counter[str] = Counter(
            slot["name"] for slot in source_slots.values() if slot["name"]
        )
        target_names: Counter[str] = Counter(
            slot["name"] for slot in target_slots.values() if slot["name"]
        )
        target_depths_by_name: dict[str, int] = {
            slot["name"]: depth
            for depth, slot in target_slots.items()
            if slot["name"] and target_names[slot["name"]] == 1
        }

        pairs: list[tuple[Optional[int], Optional[int]]] = []
        paired_targets: set[int] = set()
        unpaired_sources: list[int] = []
        for depth, slot in sorted(source_slots.items()):
            name: str = slot["name"]
            if name and source_names[name] == 1 and name in target_depths_by_name:
                pairs.append((depth, target_depths_by_name[name]))
                paired_targets.add(target_depths_by_name[name])
            else:
                unpaired_sources.append(depth)

        for depth in unpaired_sources:
            if depth in target_slots and depth not in paired_targets:
                pairs.append((depth, depth))
                paired_targets.add(depth)
            else:
                pairs.append((depth, None))

        for depth in sorted(target_slots):
            if depth not in paired_targets:
                pairs.append((None, depth))

        return pairs

    @staticmethod
    def __get_slot_change_kind(
        source_depth: Optional[int], target_depth: Optional[int]
    ) -> ChangeKind:
        """
        Args:
            source_depth (Optional[int]): Depth of the source slot, None if missing.
            target_depth (Optional[int]): Depth of the target slot, None if missing.

        Returns:
            ChangeKind: Kind of the change of a pair of slots.
        """

        if source_depth is None:
            return ChangeKind.Added

        if target_depth is None:
            return ChangeKind.Removed

        return ChangeKind.Changed

    @staticmethod
    def __diff_frame_property(
        key: ElementKey,
        label: str,
        field: str,
        before: Optional[str],
        after: Optional[str],
    ) -> list[ElementChange]:
        """
        Compares a property of a frame.

        Args:
            key (ElementKey): Address of the property.
            label (str): Readable name of the frame.
            field (str): Name of the compared field.
            before (Optional[str]): Value in the source, None if missing.
            after (Optional[str]): Value in the target, None if missing.

        Returns:
            list[ElementChange]: The change, if any.
        """

        if before == after:
            return []

        return [
            ElementChange(
                key=key,
                kind=ChangeKind.between(before, after),
                label=label,
                fields={field: FieldChange(before=before, after=after)},
            )
        ]

    @staticmethod
    def __get_labels(frame: Optional[jpype.JObject]) -> Optional[str]:
        """
        Args:
            frame (Optional[jpype.JObject]): A frame, if any.

        Returns:
            Optional[str]: Its labels, comma-separated; None if it has none.
        """

        if frame is None or frame.labels.isEmpty():
            return None

        return ",".join(sorted(str(label) for label in frame.labels))

    @staticmethod
    def __hash_actions(frame: Optional[jpype.JObject]) -> Optional[str]:
        """
        Args:
            frame (Optional[jpype.JObject]): A frame, if any.

        Returns:
            Optional[str]: Hash of the bytecode of its scripts; None if it has none.
        """

        if frame is None or frame.actions.isEmpty():
            return None

        return DiffContext.hash_bytes(
            b"".join(SwfDocument.get_action_bytes(action) for action in frame.actions)
        )

    @staticmethod
    def __is_defined_timeline(document: SwfDocument, character_id: int) -> bool:
        """
        Args:
            document (SwfDocument): A file.
            character_id (int): Id of a character of the file.

        Returns:
            bool: Whether the character is the root or a sprite defined in the file.
        """

        return character_id == SwfDocument.ROOT_ID or (
            document.has_definition(character_id) and document.is_timeline(character_id)
        )
