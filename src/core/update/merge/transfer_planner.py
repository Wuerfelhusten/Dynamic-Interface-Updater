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
from .merge_decision import MergeDecision
from .merge_outcome import MergeOutcome
from .merge_policy import MergePolicy
from .ownership import Ownership
from .restyled_graphics import RestyledGraphics
from .three_way_merger import ThreeWayMerger
from .transfer_plan import TransferPlan


class TransferPlanner:
    """
    Plans how a reskin's look gets onto the new version of a file: turns the decisions
    about the update's changes around into the changes of the reskin to write.
    """

    SCRIPT_KINDS: frozenset[ElementKind] = frozenset(
        {ElementKind.ClassScript, ElementKind.FrameScript}
    )
    """Element kinds that are scripts."""

    CHARACTER_FIELD: str = "character"
    """Field of slots with the placed character."""

    FRAMES_FIELD: str = "frames"
    """Field of frame counts with the number of frames."""

    MATRIX_FIELD: str = "matrix"
    """Field of slots with the position and size."""

    SIZE_PARTS: list[str] = [
        "hasRotate",
        "hasScale",
        "rotateSkew0",
        "rotateSkew1",
        "scaleX",
        "scaleY",
    ]
    """Parts of a matrix that fit the size of the placed character."""

    COLOR_FIELDS: frozenset[str] = frozenset(
        {"color_transform", "filters", "blend_mode"}
    )
    """Fields of slots that change the colors of the placed character."""

    SCALING_GRID: str = "DefineScalingGrid"
    """Attachment that says how a sprite is stretched (9-slice)."""

    INVERSE_CHANGES: dict[ChangeKind, ChangeKind] = {
        ChangeKind.Added: ChangeKind.Removed,
        ChangeKind.Removed: ChangeKind.Added,
        ChangeKind.Changed: ChangeKind.Changed,
    }
    """Changes mapped to those that undo them."""

    __path: str
    __new_references: dict[str, str]
    __missing_references: set[str]
    __ownership: Ownership
    __graphics: RestyledGraphics

    def __init__(
        self,
        path: str,
        new_references: dict[str, str],
        missing_references: set[str],
        ownership: Ownership,
        graphics: RestyledGraphics,
    ) -> None:
        """
        Args:
            path (str): Path of the file, part of the conflict ids.
            new_references (dict[str, str]):
                References to characters only in the reskin mapped to the references of
                equal characters of the new version.
            missing_references (set[str]):
                References of the reskin to characters that do not exist.
            ownership (Ownership): Knows the side elements belong to.
            graphics (RestyledGraphics): Knows the graphics the sides replaced.
        """

        self.__path = path
        self.__new_references = new_references
        self.__missing_references = missing_references
        self.__ownership = ownership
        self.__graphics = graphics

    def plan(
        self, decisions: list[MergeDecision], update_diff: SwfDiff, reskin_diff: SwfDiff
    ) -> TransferPlan:
        """
        Plans the changes to write.

        Args:
            decisions (list[MergeDecision]): Decisions about the update's changes.
            update_diff (SwfDiff): Changes from the old to the new version.
            reskin_diff (SwfDiff): Changes from the old version to the reskin.

        Returns:
            TransferPlan: The plan.
        """

        reskin_changes: dict[ElementKey, ElementChange] = {
            change.key: change for change in reskin_diff.changes
        }
        scripts: dict[ElementKey, MergeDecision] = {
            decision.key: decision
            for decision in decisions
            if decision.key.kind in TransferPlanner.SCRIPT_KINDS
        }
        # Every conflict was decided from the update's side already.
        policy = MergePolicy(
            choices={
                decision.conflict_id: (
                    ConflictChoice.Reskin
                    if decision.outcome == MergeOutcome.ConflictUpdate
                    else ConflictChoice.Update
                )
                for decision in decisions
                if decision.conflict_id is not None
            }
        )

        removed: set[int] = {
            change.key.character_id
            for change in update_diff.get_changes(ElementKind.Character)
            if change.kind == ChangeKind.Removed
        }
        cuts: dict[int, int] = TransferPlanner.__find_cuts(reskin_diff)
        blocked_cuts: set[int] = TransferPlanner.__find_blocked_cuts(
            cuts, update_diff, reskin_diff
        )

        transfers: list[MergeDecision] = []
        skipped: list[MergeDecision] = []
        for transfer in ThreeWayMerger(policy, self.__path, self.__new_references).merge(
            reskin_diff, update_diff
        ):
            timeline_id: int = transfer.key.character_id
            # Nothing uses a character the update removed, unless the reskin's own
            # characters do; it is copied with its look then.
            if timeline_id in removed and transfer.change != ChangeKind.Added:
                continue

            if timeline_id in cuts and (transfer.key.frame or 0) > cuts[timeline_id]:
                continue

            if (
                timeline_id in blocked_cuts
                and transfer.key.kind == ElementKind.FrameCount
            ):
                skipped.append(transfer)
                continue

            script: Optional[MergeDecision] = scripts.get(transfer.key)
            if script is not None:
                transfers.extend(TransferPlanner.__plan_script(transfer, script))
            elif not transfer.outcome.writes:
                continue
            elif (
                transfer.key.kind == ElementKind.Character
                and transfer.change == ChangeKind.Removed
            ):
                # A character nothing places any more does no harm.
                continue
            elif self.__shows_nothing(reskin_changes[transfer.key], transfer):
                skipped.append(transfer)
            elif (
                transfer.outcome == MergeOutcome.Applied
                and not self.__ownership.allows(
                    reskin_changes[transfer.key], TransferPlanner.__get_field(transfer)
                )
            ):
                skipped.append(transfer)
            else:
                transfers.append(transfer)

        return TransferPlan(
            transfers=transfers,
            restored=self.__restore_look(decisions, transfers),
            skipped=skipped,
        )

    def __shows_nothing(self, change: ElementChange, transfer: MergeDecision) -> bool:
        """
        Args:
            change (ElementChange): A change of the reskin.
            transfer (MergeDecision): Decision about it.

        Returns:
            bool: Whether the change places a character that does not exist.
        """

        character: Optional[FieldChange] = change.fields.get(
            TransferPlanner.CHARACTER_FIELD
        )

        return (
            change.key.kind == ElementKind.Slot
            and transfer.field
            in (TransferPlanner.CHARACTER_FIELD, MergeDecision.WHOLE_ELEMENT)
            and character is not None
            and character.after in self.__missing_references
        )

    @staticmethod
    def __find_cuts(reskin_diff: SwfDiff) -> dict[int, int]:
        """
        Args:
            reskin_diff (SwfDiff): Changes from the old version to the reskin.

        Returns:
            dict[int, int]: Timelines the reskin shortened mapped to their frame counts.
        """

        cuts: dict[int, int] = {}
        for change in reskin_diff.get_changes(ElementKind.FrameCount):
            frames: FieldChange = change.fields[TransferPlanner.FRAMES_FIELD]
            if int(frames.after or 0) < int(frames.before or 0):
                cuts[change.key.character_id] = int(frames.after or 0)

        return cuts

    @staticmethod
    def __find_blocked_cuts(
        cuts: dict[int, int], update_diff: SwfDiff, reskin_diff: SwfDiff
    ) -> set[int]:
        """
        Finds shortened timelines whose missing frames the new version needs, because
        they have labels or scripts or the update changed their number.

        Args:
            cuts (dict[int, int]): Shortened timelines mapped to their frame counts.
            update_diff (SwfDiff): Changes from the old to the new version.
            reskin_diff (SwfDiff): Changes from the old version to the reskin.

        Returns:
            set[int]: Ids of the timelines.
        """

        blocked: set[int] = {
            change.key.character_id
            for change in update_diff.get_changes(ElementKind.FrameCount)
            if change.key.character_id in cuts
        }
        for change in [*update_diff.changes, *reskin_diff.changes]:
            timeline_id: int = change.key.character_id
            if (
                change.key.kind in (ElementKind.FrameLabel, ElementKind.FrameScript)
                and timeline_id in cuts
                and (change.key.frame or 0) > cuts[timeline_id]
            ):
                blocked.add(timeline_id)

        return blocked

    @staticmethod
    def __plan_script(
        transfer: MergeDecision, script: MergeDecision
    ) -> list[MergeDecision]:
        """
        Plans a script that both sides changed.

        Args:
            transfer (MergeDecision): Decision about the reskin's change.
            script (MergeDecision): Decision about the update's change.

        Returns:
            list[MergeDecision]: The change to write, if any.
        """

        if script.script is not None:
            return [
                transfer.model_copy(
                    update={"outcome": MergeOutcome.Merged, "script": script.script}
                )
            ]

        # A merge without own bytecode equals the reskin's script.
        keeps_reskin: bool = (
            script.outcome in (MergeOutcome.ConflictReskin, MergeOutcome.AlreadyPresent)
            or bool(script.script_conflicts)
        ) and script.update != script.reskin

        return (
            [transfer.model_copy(update={"outcome": MergeOutcome.Applied})]
            if keeps_reskin
            else []
        )

    def __restore_look(
        self, decisions: list[MergeDecision], transfers: list[MergeDecision]
    ) -> list[MergeDecision]:
        """
        Finds colors, sizes and scaling grids the update changed to fit its own graphics
        although the reskin's graphics are shown there; they go back to what the reskin
        has.

        Args:
            decisions (list[MergeDecision]): Decisions about the update's changes.
            transfers (list[MergeDecision]): The planned changes.

        Returns:
            list[MergeDecision]: Additional changes to write.
        """

        kept_characters: set[ElementKey] = {
            decision.key
            for decision in decisions
            if decision.key.kind == ElementKind.Slot
            and decision.field == TransferPlanner.CHARACTER_FIELD
            and decision.outcome == MergeOutcome.ConflictReskin
        }
        planned: set[tuple[ElementKey, str]] = {
            (transfer.key, transfer.field)
            for transfer in transfers
            if not set(transfer.parts).isdisjoint(TransferPlanner.SIZE_PARTS)
            or not transfer.parts
        }

        restored: list[MergeDecision] = []
        for decision in decisions:
            if (
                decision.outcome != MergeOutcome.Applied
                or (decision.key, decision.field) in planned
            ):
                continue

            parts: list[str] = []
            if decision.key.kind == ElementKind.Attachment:
                if (
                    decision.key.name != TransferPlanner.SCALING_GRID
                    or not self.__graphics.is_both(decision.key)
                ):
                    continue
            elif decision.key.kind != ElementKind.Slot:
                continue
            elif decision.field in TransferPlanner.COLOR_FIELDS:
                if not self.__graphics.is_reskins(decision.key):
                    continue
            elif decision.field == TransferPlanner.MATRIX_FIELD:
                if (
                    decision.reskin in (None, "null")
                    or decision.update in (None, "null")
                    or not (
                        decision.key in kept_characters
                        or self.__graphics.is_both(decision.key)
                    )
                ):
                    continue
                parts = list(TransferPlanner.SIZE_PARTS)
            else:
                continue

            restored.append(
                decision.model_copy(
                    update={
                        "change": TransferPlanner.INVERSE_CHANGES[decision.change],
                        "update": decision.reskin,
                        "reskin": decision.update,
                        "parts": parts,
                    }
                )
            )

        return restored

    @staticmethod
    def __get_field(decision: MergeDecision) -> Optional[str]:
        """
        Args:
            decision (MergeDecision): A decision.

        Returns:
            Optional[str]: Its field; None for the whole element.
        """

        return None if decision.field == MergeDecision.WHOLE_ELEMENT else decision.field
