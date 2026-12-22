"""
Copyright (c) Modding Forge
"""

from typing import Optional

import pytest

from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange
from core.update.element.swf_diff import SwfDiff
from core.update.merge.conflict_choice import ConflictChoice
from core.update.merge.merge_decision import MergeDecision
from core.update.merge.merge_outcome import MergeOutcome
from core.update.merge.merge_policy import MergePolicy
from core.update.merge.three_way_merger import ThreeWayMerger


class TestThreeWayMerger:
    """
    Tests `core.update.merge.three_way_merger.ThreeWayMerger`.
    """

    SLOT: ElementKey = ElementKey(
        kind=ElementKind.Slot, character_id=10, frame=1, depth=1
    )
    """Address of the slot most tests change."""

    @staticmethod
    def change(
        kind: ChangeKind,
        fields: dict[str, tuple[Optional[str], Optional[str]]],
        key: ElementKey = SLOT,
    ) -> ElementChange:
        """
        Creates a change.

        Args:
            kind (ChangeKind): Kind of the change.
            fields (dict[str, tuple[Optional[str], Optional[str]]]):
                Fields mapped to their old and new values.
            key (ElementKey, optional): Address of the element. Defaults to `SLOT`.

        Returns:
            ElementChange: The change.
        """

        return ElementChange(
            key=key,
            kind=kind,
            label="Menu frame 1 depth 1",
            fields={
                name: FieldChange(before=before, after=after)
                for name, (before, after) in fields.items()
            },
        )

    @staticmethod
    def merge(
        update: list[ElementChange],
        reskin: list[ElementChange],
        policy: Optional[MergePolicy] = None,
        update_references: Optional[dict[str, str]] = None,
    ) -> list[MergeDecision]:
        """
        Merges two lists of changes of `menu.swf`.

        Args:
            update (list[ElementChange]): Changes of the update.
            reskin (list[ElementChange]): Changes of the reskin.
            policy (Optional[MergePolicy], optional): Policy. Defaults to the owner wins.
            update_references (Optional[dict[str, str]], optional):
                Corresponding references of new characters. Defaults to None.

        Returns:
            list[MergeDecision]: The decisions.
        """

        return ThreeWayMerger(
            policy or MergePolicy(), "menu.swf", update_references
        ).merge(SwfDiff(changes=update), SwfDiff(changes=reskin))

    def test_merge_independent_fields(self) -> None:
        """
        Tests that the update's move of a placement is applied although the reskin
        recolored it.
        """

        # given
        update = TestThreeWayMerger.change(ChangeKind.Changed, {"matrix": ("A", "B")})
        reskin = TestThreeWayMerger.change(
            ChangeKind.Changed, {"color_transform": ("C", "D")}
        )

        # when
        decisions: list[MergeDecision] = TestThreeWayMerger.merge([update], [reskin])

        # then
        assert [(d.field, d.outcome) for d in decisions] == [
            ("matrix", MergeOutcome.Applied)
        ]

    def test_merge_equal_change_is_already_present(self) -> None:
        """
        Tests that a field changed equally by both needs nothing.
        """

        # given
        update = TestThreeWayMerger.change(ChangeKind.Changed, {"matrix": ("A", "B")})

        # when
        decisions: list[MergeDecision] = TestThreeWayMerger.merge([update], [update])

        # then
        assert decisions[0].outcome == MergeOutcome.AlreadyPresent

    def test_merge_conflict_follows_policy(self) -> None:
        """
        Tests that different changes of a field are conflicts the owner of the element
        wins, here the reskin for its look, unless a single choice decides otherwise.
        """

        # given
        update = TestThreeWayMerger.change(ChangeKind.Changed, {"matrix": ("A", "B")})
        reskin = TestThreeWayMerger.change(ChangeKind.Changed, {"matrix": ("A", "C")})

        # when
        by_default: MergeDecision = TestThreeWayMerger.merge([update], [reskin])[0]
        conflict_id: Optional[str] = by_default.conflict_id
        assert conflict_id is not None
        chosen: MergeDecision = TestThreeWayMerger.merge(
            [update],
            [reskin],
            MergePolicy(choices={conflict_id: ConflictChoice.Update}),
        )[0]

        # then
        assert by_default.outcome == MergeOutcome.ConflictReskin
        assert (by_default.base, by_default.update, by_default.reskin) == ("A", "B", "C")
        assert chosen.outcome == MergeOutcome.ConflictUpdate

    def test_merge_removal_of_changed_element_is_conflict(self) -> None:
        """
        Tests that removing a slot the reskin changed is a conflict about the whole
        element.
        """

        # given
        update = TestThreeWayMerger.change(ChangeKind.Removed, {"matrix": ("A", None)})
        reskin = TestThreeWayMerger.change(ChangeKind.Changed, {"matrix": ("A", "C")})

        # when
        decisions: list[MergeDecision] = TestThreeWayMerger.merge(
            [update], [reskin], MergePolicy(default=ConflictChoice.Reskin)
        )

        # then
        assert [(d.field, d.outcome) for d in decisions] == [
            (MergeDecision.WHOLE_ELEMENT, MergeOutcome.ConflictReskin)
        ]

    def test_merge_added_characters_never_correspond(self) -> None:
        """
        Tests that characters added by both are applied, although both are addressed by
        equal numbers of their own files.
        """

        # given
        key = ElementKey(kind=ElementKind.Character, character_id=300)
        added = TestThreeWayMerger.change(
            ChangeKind.Added, {"type": (None, "DefineShape")}, key
        )

        # when
        decisions: list[MergeDecision] = TestThreeWayMerger.merge([added], [added])

        # then
        assert decisions[0].outcome == MergeOutcome.Applied

    @pytest.mark.parametrize(
        "field, expected",
        [
            ("matrix", MergeOutcome.ConflictReskin),
            ("character", MergeOutcome.ConflictReskin),
            ("name", MergeOutcome.ConflictUpdate),
        ],
    )
    def test_merge_conflict_follows_ownership(
        self, field: str, expected: MergeOutcome
    ) -> None:
        """
        Tests that the look of an instance belongs to the reskin and its name, which
        scripts use, to the update.
        """

        # given
        update = TestThreeWayMerger.change(ChangeKind.Changed, {field: ("A", "B")})
        reskin = TestThreeWayMerger.change(ChangeKind.Changed, {field: ("A", "C")})

        # when / then
        assert TestThreeWayMerger.merge([update], [reskin])[0].outcome == expected

    def test_merge_new_references(self) -> None:
        """
        Tests that references to new characters only equal the reskin's when they are
        known to correspond.
        """

        # given
        update = TestThreeWayMerger.change(
            ChangeKind.Changed, {"character": ("5", "new:300")}
        )
        reskin = TestThreeWayMerger.change(
            ChangeKind.Changed, {"character": ("5", "new:300")}
        )

        # when
        unknown: MergeDecision = TestThreeWayMerger.merge([update], [reskin])[0]
        known: MergeDecision = TestThreeWayMerger.merge(
            [update], [reskin], update_references={"new:300": "new:300"}
        )[0]

        # then
        assert unknown.outcome == MergeOutcome.ConflictReskin
        assert known.outcome == MergeOutcome.AlreadyPresent

    def test_merge_different_parts_of_structures(self) -> None:
        """
        Tests that update and reskin changing different parts of a matrix are merged
        part by part instead of conflicting.
        """

        # given
        update = TestThreeWayMerger.change(
            ChangeKind.Changed, {"matrix": ("M(x=0,y=0)", "M(x=40,y=0)")}
        )
        reskin = TestThreeWayMerger.change(
            ChangeKind.Changed, {"matrix": ("M(x=0,y=0)", "M(x=0,y=60)")}
        )
        present = TestThreeWayMerger.change(
            ChangeKind.Changed, {"matrix": ("M(x=0,y=0)", "M(x=40,y=60)")}
        )

        # when
        merged: MergeDecision = TestThreeWayMerger.merge([update], [reskin])[0]
        already: MergeDecision = TestThreeWayMerger.merge([update], [present])[0]

        # then
        assert (merged.outcome, merged.parts) == (MergeOutcome.Applied, ["x"])
        assert already.outcome == MergeOutcome.AlreadyPresent

    def test_merge_same_part_of_structures_is_conflict(self) -> None:
        """
        Tests that update and reskin changing the same part of a matrix differently
        conflict.
        """

        # given
        update = TestThreeWayMerger.change(
            ChangeKind.Changed, {"matrix": ("M(x=0,y=0)", "M(x=40,y=0)")}
        )
        reskin = TestThreeWayMerger.change(
            ChangeKind.Changed, {"matrix": ("M(x=0,y=0)", "M(x=20,y=60)")}
        )

        # when
        decision: MergeDecision = TestThreeWayMerger.merge([update], [reskin])[0]

        # then
        assert decision.outcome == MergeOutcome.ConflictReskin
        assert decision.parts == []
