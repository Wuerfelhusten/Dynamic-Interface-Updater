"""
Copyright (c) Modding Forge
"""

from typing import Optional, cast

from core.update.change_formatter import ChangeFormatter
from core.update.element.change_kind import ChangeKind
from core.update.element.diff_context import DiffContext
from core.update.element.element_change import ElementChange
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange
from core.update.element.swf_diff import SwfDiff

from .conflict_choice import ConflictChoice
from .merge_decision import MergeDecision
from .merge_outcome import MergeOutcome
from .merge_policy import MergePolicy
from .ownership import Ownership


class ThreeWayMerger:
    """
    Merges the changes of an update (old → new version) with those of a reskin
    (old version → reskin), field by field: a field the reskin did not change takes
    the update's value, equal changes need nothing, different changes are conflicts
    decided by the policy. Both diffs must start from the same old version.
    """

    __policy: MergePolicy
    __file_path: str
    __ownership: Ownership
    __update_references: dict[str, str]
    __shortened_timelines: dict[int, int]

    def __init__(
        self,
        policy: MergePolicy,
        file_path: str,
        update_references: Optional[dict[str, str]] = None,
        ownership: Optional[Ownership] = None,
    ) -> None:
        """
        Args:
            policy (MergePolicy): Decides conflicts.
            file_path (str): Path of the merged file, part of the conflict ids.
            update_references (Optional[dict[str, str]], optional):
                References to characters that only exist in the new version
                (`new:<id>`) mapped to the equal references of the reskin, known once
                the characters were copied into it. Without them, such references never
                equal the reskin's. Defaults to None.
            ownership (Optional[Ownership], optional):
                Knows the side elements belong to. Defaults to one without needed names.
        """

        self.__policy = policy
        self.__file_path = file_path
        self.__ownership = ownership or Ownership()
        self.__update_references = update_references or {}
        self.__shortened_timelines = {}

    def merge(self, update_diff: SwfDiff, reskin_diff: SwfDiff) -> list[MergeDecision]:
        """
        Decides every change of the update.

        Args:
            update_diff (SwfDiff): Changes from the old to the new version.
            reskin_diff (SwfDiff): Changes from the old version to the reskin.

        Returns:
            list[MergeDecision]: The decisions, in the order of the update's changes.
        """

        # Added characters are addressed by ids of their own file, which never
        # correspond between both diffs.
        reskin_changes: dict[ElementKey, ElementChange] = {
            change.key: change
            for change in reskin_diff.changes
            if not ThreeWayMerger.__is_added_character(change)
        }

        self.__shortened_timelines = ThreeWayMerger.__find_shortened_timelines(
            update_diff, reskin_diff
        )

        decisions: list[MergeDecision] = []
        for change in update_diff.changes:
            if ThreeWayMerger.__is_added_character(change):
                reference: str = f"{DiffContext.NEW_PREFIX}{change.key.character_id}"
                decisions.append(
                    self.__decide_whole(
                        change,
                        None,
                        MergeOutcome.AlreadyPresent
                        if reference in self.__update_references
                        else MergeOutcome.Applied,
                    )
                )
                continue

            decisions.extend(self.__merge_change(change, reskin_changes.get(change.key)))

        return decisions

    def __merge_change(
        self, update: ElementChange, reskin: Optional[ElementChange]
    ) -> list[MergeDecision]:
        """
        Decides a change of the update.

        Args:
            update (ElementChange): The update's change.
            reskin (Optional[ElementChange]): The reskin's change of the element, if any.

        Returns:
            list[MergeDecision]: The decisions.
        """

        if reskin is None:
            if update.kind == ChangeKind.Changed:
                return [
                    self.__decide_field(update, name, None, MergeOutcome.Applied)
                    for name in update.fields
                ]

            return [self.__decide_whole(update, None, MergeOutcome.Applied)]

        if update.kind == ChangeKind.Changed and reskin.kind == ChangeKind.Changed:
            return [self.__merge_field(update, reskin, name) for name in update.fields]

        if update.kind == reskin.kind and (
            update.kind == ChangeKind.Removed or self.__equal_fields(update, reskin)
        ):
            return [self.__decide_whole(update, reskin, MergeOutcome.AlreadyPresent)]

        return [
            self.__decide_whole(update, reskin, self.__resolve_conflict(update, reskin))
        ]

    def __merge_field(
        self, update: ElementChange, reskin: ElementChange, name: str
    ) -> MergeDecision:
        """
        Decides a field changed by the update of an element also changed by the reskin.

        Args:
            update (ElementChange): The update's change.
            reskin (ElementChange): The reskin's change.
            name (str): Name of the field.

        Returns:
            MergeDecision: The decision.
        """

        if name not in reskin.fields:
            return self.__decide_field(update, name, reskin, MergeOutcome.Applied)

        if self.__equal_values(update.fields[name].after, reskin.fields[name].after):
            return self.__decide_field(update, name, reskin, MergeOutcome.AlreadyPresent)

        parts: Optional[list[str]] = ThreeWayMerger.__merge_parts(
            update.fields[name].before,
            update.fields[name].after,
            reskin.fields[name].after,
        )
        if parts is not None:
            return self.__decide_field(
                update,
                name,
                reskin,
                MergeOutcome.Applied if parts else MergeOutcome.AlreadyPresent,
                parts,
            )

        return self.__decide_field(
            update, name, reskin, self.__resolve_conflict(update, reskin, name)
        )

    def __decide_field(
        self,
        update: ElementChange,
        name: str,
        reskin: Optional[ElementChange],
        outcome: MergeOutcome,
        parts: Optional[list[str]] = None,
    ) -> MergeDecision:
        """
        Creates the decision about a field.

        Args:
            update (ElementChange): The update's change.
            name (str): Name of the field.
            reskin (Optional[ElementChange]): The reskin's change, if any.
            outcome (MergeOutcome): Outcome of the decision.
            parts (Optional[list[str]], optional):
                Parts of a structured value taken from the update. Defaults to None.

        Returns:
            MergeDecision: The decision.
        """

        base: Optional[str] = update.fields[name].before
        reskin_value: Optional[str] = base
        if reskin is not None and name in reskin.fields:
            reskin_value = reskin.fields[name].after

        return MergeDecision(
            key=update.key,
            label=update.label,
            field=name,
            change=update.kind,
            outcome=outcome,
            base=base,
            update=update.fields[name].after,
            reskin=reskin_value,
            conflict_id=(
                self.__get_conflict_id(update.key, name) if outcome.is_conflict else None
            ),
            parts=parts or [],
        )

    def __decide_whole(
        self,
        update: ElementChange,
        reskin: Optional[ElementChange],
        outcome: MergeOutcome,
    ) -> MergeDecision:
        """
        Creates the decision about adding or removing a whole element, or about an
        element the reskin removed.

        Args:
            update (ElementChange): The update's change.
            reskin (Optional[ElementChange]): The reskin's change, if any.
            outcome (MergeOutcome): Outcome of the decision.

        Returns:
            MergeDecision: The decision.
        """

        base_present: bool = update.kind != ChangeKind.Added
        reskin_present: bool = base_present
        if reskin is not None:
            reskin_present = reskin.kind != ChangeKind.Removed

        return MergeDecision(
            key=update.key,
            label=update.label,
            field=MergeDecision.WHOLE_ELEMENT,
            change=update.kind,
            outcome=outcome,
            base=MergeDecision.PRESENT if base_present else None,
            update=None if update.kind == ChangeKind.Removed else MergeDecision.PRESENT,
            reskin=MergeDecision.PRESENT if reskin_present else None,
            conflict_id=(
                self.__get_conflict_id(update.key, MergeDecision.WHOLE_ELEMENT)
                if outcome.is_conflict
                else None
            ),
        )

    def __resolve_conflict(
        self,
        update: ElementChange,
        reskin: ElementChange,
        name: str = MergeDecision.WHOLE_ELEMENT,
    ) -> MergeOutcome:
        """
        Args:
            update (ElementChange): The update's change.
            reskin (ElementChange): The reskin's change.
            name (str, optional): Name of the conflicting field. Defaults to the whole
                element.

        Returns:
            MergeOutcome: Outcome chosen by the policy.
        """

        conflict_id: str = self.__get_conflict_id(update.key, name)
        choice: ConflictChoice = self.__policy.choose(
            conflict_id,
            self.__ownership.get_winner(
                update, reskin, None if name == MergeDecision.WHOLE_ELEMENT else name
            ),
        )
        # Frames the reskin cut from a timeline would have to be restored to apply the
        # update there; unless decided otherwise, the reskin's cut stays.
        frame_count: Optional[int] = self.__shortened_timelines.get(
            update.key.character_id
        )
        if (
            frame_count is not None
            and update.key.frame is not None
            and update.key.frame > frame_count
        ):
            choice = self.__policy.choices.get(conflict_id, ConflictChoice.Reskin)

        return (
            MergeOutcome.ConflictUpdate
            if choice == ConflictChoice.Update
            else MergeOutcome.ConflictReskin
        )

    @staticmethod
    def __find_shortened_timelines(
        update_diff: SwfDiff, reskin_diff: SwfDiff
    ) -> dict[int, int]:
        """
        Finds timelines the reskin shortened while the update kept their length.

        Args:
            update_diff (SwfDiff): Changes from the old to the new version.
            reskin_diff (SwfDiff): Changes from the old version to the reskin.

        Returns:
            dict[int, int]: Ids of the timelines mapped to their frame counts in the
                reskin.
        """

        update_counts: set[int] = {
            change.key.character_id
            for change in update_diff.get_changes(ElementKind.FrameCount)
        }
        shortened: dict[int, int] = {}
        for change in reskin_diff.get_changes(ElementKind.FrameCount):
            frames: Optional[FieldChange] = change.fields.get("frames")
            if (
                frames is not None
                and frames.before is not None
                and frames.after is not None
                and int(frames.after) < int(frames.before)
                and change.key.character_id not in update_counts
            ):
                shortened[change.key.character_id] = int(frames.after)

        return shortened

    @staticmethod
    def __merge_parts(
        base: Optional[str], update: Optional[str], reskin: Optional[str]
    ) -> Optional[list[str]]:
        """
        Merges a structured value (like a matrix) part by part.

        Args:
            base (Optional[str]): Value of the old version.
            update (Optional[str]): Value of the new version.
            reskin (Optional[str]): Value of the reskin.

        Returns:
            Optional[list[str]]:
                Parts to take from the update, empty if the reskin has them already;
                None if the values are no structures of one type or both changed a
                part differently.
        """

        values: list[Optional[str]] = [base, update, reskin]
        structures: list[Optional[dict[str, str]]] = [
            ChangeFormatter.split_structure(value) for value in values
        ]
        types: set[str] = {value.partition("(")[0] for value in values if value}
        if any(structure is None for structure in structures) or len(types) != 1:
            return None

        base_parts, update_parts, reskin_parts = (
            cast(dict[str, str], structure) for structure in structures
        )
        parts: list[str] = []
        for name in sorted(set(base_parts) | set(update_parts) | set(reskin_parts)):
            update_value: Optional[str] = update_parts.get(name)
            reskin_value: Optional[str] = reskin_parts.get(name)
            if update_value == base_parts.get(name) or update_value == reskin_value:
                continue

            if reskin_value != base_parts.get(name):
                return None

            parts.append(name)

        return parts

    def __equal_fields(self, update: ElementChange, reskin: ElementChange) -> bool:
        """
        Args:
            update (ElementChange): The update's change.
            reskin (ElementChange): The reskin's change of the same element.

        Returns:
            bool: Whether both lead to equal values in all fields.
        """

        return set(update.fields) == set(reskin.fields) and all(
            self.__equal_values(update.fields[name].after, reskin.fields[name].after)
            for name in update.fields
        )

    def __equal_values(
        self, update_value: Optional[str], reskin_value: Optional[str]
    ) -> bool:
        """
        Compares a value of the new version with a value of the reskin. References to
        characters that only exist in one of both files are only equal if they are known
        to correspond.

        Args:
            update_value (Optional[str]): Value of the new version.
            reskin_value (Optional[str]): Value of the reskin.

        Returns:
            bool: Whether both values are equal.
        """

        if update_value is not None and update_value.startswith(DiffContext.NEW_PREFIX):
            return self.__update_references.get(update_value) == reskin_value

        if reskin_value is not None and reskin_value.startswith(DiffContext.NEW_PREFIX):
            return False

        return update_value == reskin_value

    def __get_conflict_id(self, key: ElementKey, name: str) -> str:
        """
        Args:
            key (ElementKey): Address of the element.
            name (str): Name of the field.

        Returns:
            str: Stable id of a conflict about the field.
        """

        return "|".join(
            [
                self.__file_path,
                key.kind,
                str(key.character_id),
                str(key.frame or ""),
                str(key.depth or ""),
                key.name or "",
                name,
            ]
        )

    @staticmethod
    def __is_added_character(change: ElementChange) -> bool:
        """
        Args:
            change (ElementChange): A change.

        Returns:
            bool: Whether the change adds a character.
        """

        return (
            change.key.kind == ElementKind.Character and change.kind == ChangeKind.Added
        )
