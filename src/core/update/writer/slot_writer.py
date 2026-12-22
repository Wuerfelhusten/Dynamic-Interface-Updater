"""
Copyright (c) Modding Forge
"""

import logging
from collections import defaultdict
from typing import Optional, cast

import jpype

from core.swf.character_mapping import CharacterMapping
from core.swf.swf_document import SwfDocument
from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.element.element_key import ElementKey
from core.update.merge.merge_decision import MergeDecision

from .character_copier import CharacterCopier
from .slot_state import SlotState
from .structure_merger import StructureMerger
from .timeline_editor import TimelineEditor
from .write_failure import WriteFailure

_Frames = dict[int, Optional[SlotState]]


class SlotWriter:
    """
    Writes merged slot decisions into the timelines of the reskin. For every depth with
    decisions, the desired state of every frame is computed from the reskin's display
    list and the update's values; then only that depth's placement tags are written
    anew, so that every other depth keeps its tags.
    """

    PLACE_OBJECT_3_FIELDS: frozenset[str] = frozenset(
        {"filters", "blend_mode", "cache_as_bitmap", "class"}
    )
    """Fields only `PlaceObject3` tags can hold."""

    DEPTH_FIELD: str = "depth"
    """Field of slot changes that moves a named instance to another depth."""

    log: logging.Logger = logging.getLogger("SlotWriter")

    __update: SwfDocument
    __reskin: SwfDocument
    __copier: CharacterCopier
    __update_mapping: CharacterMapping
    __update_states: dict[tuple[int, int], _Frames]

    def __init__(
        self,
        update: SwfDocument,
        reskin: SwfDocument,
        copier: CharacterCopier,
        update_mapping: CharacterMapping,
    ) -> None:
        """
        Args:
            update (SwfDocument): New version of the file.
            reskin (SwfDocument): The reskin being written.
            copier (CharacterCopier): Resolves characters of the new version.
            update_mapping (CharacterMapping): Old version mapped to the new version.
        """

        self.__update = update
        self.__reskin = reskin
        self.__copier = copier
        self.__update_mapping = update_mapping
        self.__update_states = {}

    def write(
        self,
        decisions: list[MergeDecision],
        update_changes: dict[ElementKey, ElementChange],
        reskin_changes: dict[ElementKey, ElementChange],
    ) -> list[WriteFailure]:
        """
        Writes slot decisions that apply the update.

        Args:
            decisions (list[MergeDecision]): Slot decisions that write.
            update_changes (dict[ElementKey, ElementChange]): The update's changes.
            reskin_changes (dict[ElementKey, ElementChange]): The reskin's changes.

        Returns:
            list[WriteFailure]: Decisions that could not be written.
        """

        by_timeline: dict[int, list[MergeDecision]] = defaultdict(list)
        for decision in decisions:
            by_timeline[decision.key.character_id].append(decision)

        failures: list[WriteFailure] = []
        for base_timeline_id, timeline_decisions in sorted(by_timeline.items()):
            failures.extend(
                self.__write_timeline(
                    base_timeline_id, timeline_decisions, update_changes, reskin_changes
                )
            )

        return failures

    def __write_timeline(
        self,
        base_timeline_id: int,
        decisions: list[MergeDecision],
        update_changes: dict[ElementKey, ElementChange],
        reskin_changes: dict[ElementKey, ElementChange],
    ) -> list[WriteFailure]:
        """
        Writes the slot decisions of a timeline.

        Args:
            base_timeline_id (int): Id of the timeline in the old version.
            decisions (list[MergeDecision]): Its slot decisions.
            update_changes (dict[ElementKey, ElementChange]): The update's changes.
            reskin_changes (dict[ElementKey, ElementChange]): The reskin's changes.

        Returns:
            list[WriteFailure]: Decisions that could not be written.
        """

        reskin_id: Optional[int] = self.__copier.get_reskin_id(base_timeline_id)
        update_id: Optional[int] = (
            SwfDocument.ROOT_ID
            if base_timeline_id == SwfDocument.ROOT_ID
            else self.__update_mapping.get_target(base_timeline_id)
        )
        if reskin_id is None or update_id is None:
            return [
                WriteFailure(decision=decision, reason="Timeline missing in the reskin.")
                for decision in decisions
            ]

        timeline: jpype.JObject = self.__get_timeline(self.__reskin, reskin_id)
        frame_count: int = int(timeline.getFrameCount())
        current: dict[int, _Frames] = self.__read_timeline(timeline, None)
        desired: dict[int, _Frames] = {
            depth: dict(frames) for depth, frames in current.items()
        }

        failures: list[WriteFailure] = []
        moves: list[tuple[MergeDecision, int, int]] = []
        wholes: list[tuple[MergeDecision, int, int]] = []
        for decision in decisions:
            frame: int = decision.key.frame or 1
            update_depth: int = SlotWriter.__get_depth(
                update_changes.get(decision.key), decision.key.depth or 0
            )
            reskin_depth: int = SlotWriter.__get_depth(
                reskin_changes.get(decision.key), decision.key.depth or 0
            )

            if decision.field == SlotWriter.DEPTH_FIELD:
                moves.append((decision, reskin_depth, update_depth))
                continue

            frames: _Frames = desired.setdefault(reskin_depth, {})
            if decision.field == MergeDecision.WHOLE_ELEMENT:
                wholes.append((decision, reskin_depth, update_depth))
                continue

            state: Optional[SlotState] = frames.get(frame)
            update_state: Optional[SlotState] = self.__get_update_state(
                update_id, update_depth, frame
            )
            if state is None or update_state is None:
                failures.append(
                    WriteFailure(decision=decision, reason="Slot missing in the reskin.")
                )
                continue

            if decision.field == SlotState.CHARACTER:
                frames[frame] = state.with_character(
                    update_state.character_id, update_state.new_instance
                )
                continue

            value: object = update_state.get_value(decision.field)
            if decision.parts:
                value = StructureMerger.merge(
                    state.get_value(decision.field), value, decision.parts
                )
            frames[frame] = state.with_value(decision.field, value)

        # Removed instances leave their depths before instances move onto them, and
        # moved instances leave their depths before new instances take them.
        for decision, reskin_depth, _ in wholes:
            if decision.change == ChangeKind.Removed:
                desired.setdefault(reskin_depth, {})[decision.key.frame or 1] = None
        failures.extend(SlotWriter.__apply_moves(moves, desired))
        for decision, reskin_depth, update_depth in wholes:
            if decision.change != ChangeKind.Removed:
                frame = decision.key.frame or 1
                desired.setdefault(reskin_depth, {})[frame] = self.__get_update_state(
                    update_id, update_depth, frame
                )

        editor: TimelineEditor = self.__get_editor(reskin_id)
        changed: bool = False
        for depth in sorted(desired):
            states: list[Optional[SlotState]] = [
                desired[depth].get(frame) for frame in range(1, frame_count + 1)
            ]
            unchanged: bool = all(
                (state is None and current.get(depth, {}).get(frame) is None)
                or (
                    state is not None and state.equals(current.get(depth, {}).get(frame))
                )
                for frame, state in enumerate(states, start=1)
            )
            if not unchanged:
                self.__write_depth(editor, depth, states)
                changed = True

        if changed:
            editor.finish()

        return failures

    def __get_update_state(
        self, update_timeline_id: int, depth: int, frame: int
    ) -> Optional[SlotState]:
        """
        Gets the state of a slot of the new version, with its character resolved in the
        reskin.

        Args:
            update_timeline_id (int): Id of the timeline in the new version.
            depth (int): Depth in the new version.
            frame (int): Frame, starting at 1.

        Returns:
            Optional[SlotState]: The state, None if the depth is empty.
        """

        key: tuple[int, int] = (update_timeline_id, depth)
        if key not in self.__update_states:
            timeline: jpype.JObject = self.__get_timeline(
                self.__update, update_timeline_id
            )
            self.__update_states[key] = self.__read_timeline(
                timeline, self.__copier
            ).get(depth, {})

        return self.__update_states[key].get(frame)

    @staticmethod
    def __read_timeline(
        timeline: jpype.JObject, copier: Optional[CharacterCopier]
    ) -> dict[int, _Frames]:
        """
        Reads the display list of every frame of a timeline.

        Args:
            timeline (jpype.JObject): FFDec's timeline.
            copier (Optional[CharacterCopier]):
                Resolves the characters of the new version in the reskin; None for
                timelines of the reskin.

        Returns:
            dict[int, _Frames]: Depths mapped to their states per frame.
        """

        states: dict[int, _Frames] = defaultdict(dict)
        origins: dict[int, Optional[jpype.JObject]] = {}
        for index in range(int(timeline.getFrameCount())):
            layers: jpype.JObject = timeline.getFrame(index).layers
            for depth in layers.keySet():
                state: jpype.JObject = layers.get(depth)
                character_id: int = int(state.characterId)
                if copier is not None:
                    character_id = copier.resolve(character_id)

                slot = SlotState.from_depth_state(
                    state, character_id, origins.get(int(depth))
                )
                origins[int(depth)] = slot.origin
                states[int(depth)][index + 1] = slot

        return states

    @staticmethod
    def __apply_moves(
        moves: list[tuple[MergeDecision, int, int]], desired: dict[int, _Frames]
    ) -> list[WriteFailure]:
        """
        Moves named instances to other depths. All moves are applied at once, so that
        instances may move onto depths that other moved instances leave.

        Args:
            moves (list[tuple[MergeDecision, int, int]]):
                Decisions with the depth in the reskin and the new depth.
            desired (dict[int, _Frames]): Desired states; changed in place.

        Returns:
            list[WriteFailure]: Moves onto depths that stay occupied.
        """

        lifted: list[tuple[MergeDecision, int, Optional[SlotState]]] = []
        for decision, reskin_depth, update_depth in moves:
            frame: int = decision.key.frame or 1
            frames: _Frames = desired.setdefault(reskin_depth, {})
            lifted.append((decision, update_depth, frames.get(frame)))
            frames[frame] = None

        failures: list[WriteFailure] = []
        for decision, update_depth, state in lifted:
            frame = decision.key.frame or 1
            target: _Frames = desired.setdefault(update_depth, {})
            if target.get(frame) is not None:
                failures.append(
                    WriteFailure(
                        decision=decision,
                        reason=f"Depth {update_depth} is used by the reskin.",
                    )
                )
                continue

            target[frame] = state

        return failures

    def __write_depth(
        self, editor: TimelineEditor, depth: int, frames: list[Optional[SlotState]]
    ) -> None:
        """
        Writes the placement tags of a depth anew.

        Args:
            editor (TimelineEditor): Editor of the timeline.
            depth (int): The depth.
            frames (list[Optional[SlotState]]): Desired state of every frame.
        """

        for tag in editor.get_depth_tags(depth):
            editor.remove(tag)

        previous: Optional[SlotState] = None
        for frame, state in enumerate(frames, start=1):
            if state is None:
                if previous is not None:
                    editor.insert_at_frame_end(frame, self.__create_removal(depth))
            elif (
                previous is None
                or state.new_instance
                or state.character_id != previous.character_id
            ):
                if previous is not None:
                    editor.insert_at_frame_end(frame, self.__create_removal(depth))
                editor.insert_at_frame_end(frame, self.__create_placement(depth, state))
            else:
                changed: list[str] = state.get_changed_fields(previous)
                if changed:
                    editor.insert_at_frame_end(
                        frame, self.__create_move(depth, state, changed)
                    )

            previous = state

    def __create_placement(self, depth: int, state: SlotState) -> jpype.JObject:
        """
        Creates a tag that places a character anew, based on the tag that placed the
        instance originally to keep properties like clip actions.

        Args:
            depth (int): The depth.
            state (SlotState): The state to place.

        Returns:
            jpype.JObject: The tag.
        """

        needs_version_3: bool = any(
            not SlotWriter.__is_default(name, state.values.get(name))
            for name in SlotWriter.PLACE_OBJECT_3_FIELDS
        )
        tag: jpype.JObject
        origin: Optional[jpype.JObject] = state.origin
        if origin is not None and (
            not needs_version_3 or str(origin.getTagName()) == "PlaceObject3"
        ):
            tag = origin.cloneTag()
            tag.setSwf(self.__reskin.swf, True)
        else:
            tag = self.__create_tag(needs_version_3)

        tag.placeFlagMove = False
        tag.depth = depth
        tag.placeFlagHasCharacter = True
        tag.characterId = state.character_id
        for name in SlotState.FIELDS:
            if name in SlotWriter.PLACE_OBJECT_3_FIELDS and not needs_version_3:
                continue

            SlotWriter.__set_field(tag, name, state.values.get(name), is_move=False)

        tag.setModified(True)

        return tag

    def __create_move(
        self, depth: int, state: SlotState, fields: list[str]
    ) -> jpype.JObject:
        """
        Creates a tag that changes fields of a placed instance.

        Args:
            depth (int): The depth.
            state (SlotState): The new state.
            fields (list[str]): The changed fields.

        Returns:
            jpype.JObject: The tag.
        """

        tag: jpype.JObject = self.__create_tag(
            any(name in SlotWriter.PLACE_OBJECT_3_FIELDS for name in fields)
        )
        tag.placeFlagMove = True
        tag.depth = depth
        for name in fields:
            SlotWriter.__set_field(tag, name, state.values.get(name), is_move=True)

        tag.setModified(True)

        return tag

    def __create_removal(self, depth: int) -> jpype.JObject:
        """
        Args:
            depth (int): The depth.

        Returns:
            jpype.JObject: A tag that removes the character at the depth.
        """

        tag: jpype.JObject = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.RemoveObject2Tag"
        )(self.__reskin.swf)
        tag.depth = depth

        return tag

    def __create_tag(self, version_3: bool) -> jpype.JObject:
        """
        Args:
            version_3 (bool): Whether filters, blend modes and the like are needed.

        Returns:
            jpype.JObject: An empty `PlaceObject2` or `PlaceObject3` tag.
        """

        name: str = "PlaceObject3Tag" if version_3 else "PlaceObject2Tag"

        return jpype.JClass(f"com.jpexs.decompiler.flash.tags.{name}")(self.__reskin.swf)

    @staticmethod
    def __set_field(tag: jpype.JObject, name: str, value: object, is_move: bool) -> None:
        """
        Sets a field of a placement tag with its flag. Moves can not leave fields out,
        so missing values become neutral ones there.

        Args:
            tag (jpype.JObject): The placement tag.
            name (str): Name of the field.
            value (object): Its value from FFDec's display list.
            is_move (bool): Whether the tag changes an instance instead of placing it.
        """

        if name == "matrix":
            if value is None and is_move:
                value = SlotWriter.__get_type_class("MATRIX")()
            tag.matrix = (
                None if value is None else SlotWriter.__get_type_class("MATRIX")(value)
            )
            tag.placeFlagHasMatrix = value is not None
        elif name == "color_transform":
            if value is None and is_move:
                value = SlotWriter.__get_type_class("CXFORMWITHALPHA")()
            tag.colorTransform = (
                None
                if value is None
                # The copy constructor would add terms the value lacks.
                else jpype.JClass("com.jpexs.helpers.Helper").deepCopy(value)
            )
            tag.placeFlagHasColorTransform = value is not None
        elif name == "name":
            if value is not None or not is_move:
                tag.name = None if value is None else str(value)
                tag.placeFlagHasName = value is not None
        elif name == "clip_depth":
            tag.clipDepth = int(str(value))
            tag.placeFlagHasClipDepth = is_move or int(str(value)) > 0
        elif name == "ratio":
            tag.ratio = int(str(value))
            tag.placeFlagHasRatio = int(str(value)) >= 0
        elif name == "filters":
            filters: jpype.JObject = jpype.JClass("java.util.ArrayList")()
            if value is not None:
                filters.addAll(value)
            tag.surfaceFilterList = filters
            tag.placeFlagHasFilterList = is_move or not filters.isEmpty()
        elif name == "blend_mode":
            tag.blendMode = int(str(value))
            tag.placeFlagHasBlendMode = is_move or int(str(value)) > 1
        elif name == "cache_as_bitmap":
            enabled: bool = str(value).lower() == "true"
            tag.bitmapCache = 1 if enabled else 0
            tag.placeFlagHasCacheAsBitmap = is_move or enabled
        elif name == "class":
            if value is not None:
                tag.className = str(value)
                tag.placeFlagHasClassName = True

    @staticmethod
    def __get_type_class(name: str) -> jpype.JClass:
        """
        Args:
            name (str): Name of a class of FFDec's types, for example `MATRIX`.

        Returns:
            jpype.JClass: The class.
        """

        return jpype.JClass(f"com.jpexs.decompiler.flash.types.{name}")

    @staticmethod
    def __is_default(name: str, value: object) -> bool:
        """
        Args:
            name (str): Name of a field only `PlaceObject3` tags hold.
            value (object): Its value.

        Returns:
            bool: Whether the value needs no `PlaceObject3` tag.
        """

        if name == "filters":
            return value is None or bool(cast(jpype.JObject, value).isEmpty())

        if name == "blend_mode":
            return int(str(value)) <= 1

        if name == "cache_as_bitmap":
            return str(value).lower() != "true"

        return value is None

    @staticmethod
    def __get_depth(change: Optional[ElementChange], default: int) -> int:
        """
        Args:
            change (Optional[ElementChange]): A slot change, if any.
            default (int): Depth of the slot in the old version.

        Returns:
            int: Depth of the slot after the change.
        """

        if change is not None and SlotWriter.DEPTH_FIELD in change.fields:
            after: Optional[str] = change.fields[SlotWriter.DEPTH_FIELD].after
            if after is not None:
                return int(after)

        return default

    def __get_timeline(self, document: SwfDocument, timeline_id: int) -> jpype.JObject:
        """
        Args:
            document (SwfDocument): A file.
            timeline_id (int): Id of a timeline; also copied sprites of the reskin.

        Returns:
            jpype.JObject: FFDec's model of the timeline.
        """

        if document is self.__reskin and timeline_id != SwfDocument.ROOT_ID:
            return self.__copier.get_reskin_tag(timeline_id).getTimeline()

        return document.get_timeline(timeline_id)

    def __get_editor(self, reskin_timeline_id: int) -> TimelineEditor:
        """
        Args:
            reskin_timeline_id (int): Id of a timeline of the reskin.

        Returns:
            TimelineEditor: Editor of the timeline.
        """

        swf: jpype.JObject = self.__reskin.swf
        if reskin_timeline_id == SwfDocument.ROOT_ID:
            return TimelineEditor(swf, swf, True)

        return TimelineEditor(
            self.__copier.get_reskin_tag(reskin_timeline_id), swf, False
        )
