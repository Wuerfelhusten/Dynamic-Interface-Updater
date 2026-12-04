"""
Copyright (c) Modding Forge
"""

from typing import Optional

import pytest

from core.swf.character_mapping import CharacterMapping
from core.swf.character_matcher import CharacterMatcher
from core.swf.match_mode import MatchMode
from core.swf.match_rule import MatchRule
from core.swf.swf_document import SwfDocument
from swf_test_builder import SwfTestBuilder


@pytest.mark.usefixtures("java_runtime")
class TestCharacterMatcher:
    """
    Tests `core.swf.character_matcher.CharacterMatcher`.
    """

    BASE_IDS: dict[str, int] = {
        "red": 1,
        "blue": 2,
        "red_copy": 3,
        "panel": 10,
        "button": 11,
        "menu": 12,
    }
    """Ids of the characters of the base file built by `build_menu()`."""

    RENUMBERED_IDS: dict[str, int] = {
        "red": 7,
        "blue": 5,
        "red_copy": 6,
        "panel": 21,
        "button": 20,
        "menu": 22,
    }
    """Ids of the same characters after a build that renumbered them, like Flash does."""

    @staticmethod
    def build_menu(
        ids: dict[str, int], blue: str = "#0000ff", extra_shape: bool = False
    ) -> SwfTestBuilder:
        """
        Builds a small menu: two red squares with equal content in an unnamed panel, a
        blue square named "icon" in a button and an exported menu placing both.

        Args:
            ids (dict[str, int]): Ids of the characters.
            blue (str, optional): Color of the blue square. Defaults to "#0000ff".
            extra_shape (bool, optional):
                Whether the menu places an additional green square. Defaults to False.

        Returns:
            SwfTestBuilder: The builder, with the root timeline not yet built.
        """

        builder = SwfTestBuilder()
        # Flash writes definitions in another order when it renumbers them.
        if ids["blue"] < ids["red"]:
            builder.add_shape(ids["blue"], blue).add_shape(ids["red"], "#ff0000")
        else:
            builder.add_shape(ids["red"], "#ff0000").add_shape(ids["blue"], blue)

        menu_children: list[tuple[int, int, Optional[str]]] = [
            (1, ids["panel"], "panel"),
            (2, ids["button"], None),
        ]
        builder.add_shape(ids["red_copy"], "#ff0000")
        if extra_shape:
            builder.add_shape(30, "#00ff00")
            menu_children.append((3, 30, None))

        return (
            builder.add_sprite(
                ids["panel"], [(1, ids["red"], None), (2, ids["red_copy"], None)]
            )
            .add_sprite(ids["button"], [(1, ids["blue"], "icon")])
            .add_sprite(ids["menu"], menu_children)
            .export("Menu", ids["menu"])
            .place(1, ids["menu"], "menu")
        )

    def test_match_renumbered_build(self) -> None:
        """
        Tests that all characters of a renumbered build are matched without using their
        ids, including two squares with equal content.
        """

        # given
        source: SwfDocument = TestCharacterMatcher.build_menu(
            TestCharacterMatcher.BASE_IDS
        ).build()
        target: SwfDocument = TestCharacterMatcher.build_menu(
            TestCharacterMatcher.RENUMBERED_IDS
        ).build()

        # when
        mapping: CharacterMapping = CharacterMatcher(
            source, target, MatchMode.SeparateBuilds
        ).match()

        # then
        assert mapping.pairs == {
            TestCharacterMatcher.BASE_IDS[key]: TestCharacterMatcher.RENUMBERED_IDS[key]
            for key in TestCharacterMatcher.BASE_IDS
        }
        assert mapping.unmatched_source == []
        assert mapping.unmatched_target == []
        assert mapping.rules[TestCharacterMatcher.BASE_IDS["menu"]] == MatchRule.Name
        assert mapping.rules[TestCharacterMatcher.BASE_IDS["red"]] == MatchRule.Slot
        assert mapping.rules[TestCharacterMatcher.BASE_IDS["blue"]] in (
            MatchRule.LeafContent,
            MatchRule.InstanceName,
        )

    def test_match_ignores_equal_ids_of_separate_builds(self) -> None:
        """
        Tests that two builds that swapped the ids of two squares are matched by
        content, not by id.
        """

        # given
        swapped_ids: dict[str, int] = dict(TestCharacterMatcher.BASE_IDS)
        swapped_ids["red"], swapped_ids["blue"] = (
            TestCharacterMatcher.BASE_IDS["blue"],
            TestCharacterMatcher.BASE_IDS["red"],
        )
        source: SwfDocument = TestCharacterMatcher.build_menu(
            TestCharacterMatcher.BASE_IDS
        ).build()
        target: SwfDocument = TestCharacterMatcher.build_menu(swapped_ids).build()

        # when
        mapping: CharacterMapping = CharacterMatcher(
            source, target, MatchMode.SeparateBuilds
        ).match()

        # then
        assert (
            mapping.get_target(TestCharacterMatcher.BASE_IDS["red"])
            == swapped_ids["red"]
        )
        assert (
            mapping.get_target(TestCharacterMatcher.BASE_IDS["blue"])
            == swapped_ids["blue"]
        )

    def test_match_changed_and_added_characters(self) -> None:
        """
        Tests that a recolored square is matched by its placement and that an added
        square stays unmatched.
        """

        # given
        source: SwfDocument = TestCharacterMatcher.build_menu(
            TestCharacterMatcher.BASE_IDS
        ).build()
        target: SwfDocument = TestCharacterMatcher.build_menu(
            TestCharacterMatcher.RENUMBERED_IDS, blue="#00ffff", extra_shape=True
        ).build()

        # when
        mapping: CharacterMapping = CharacterMatcher(
            source, target, MatchMode.SeparateBuilds
        ).match()

        # then
        assert (
            mapping.get_target(TestCharacterMatcher.BASE_IDS["blue"])
            == TestCharacterMatcher.RENUMBERED_IDS["blue"]
        )
        assert mapping.rules[TestCharacterMatcher.BASE_IDS["blue"]] == (
            MatchRule.InstanceName
        )
        assert mapping.unmatched_source == []
        assert mapping.unmatched_target == [30]

    def test_match_leaves_ambiguous_characters_unmatched(self) -> None:
        """
        Tests that unplaced characters with equal content are not guessed.
        """

        # given
        source: SwfDocument = (
            SwfTestBuilder().add_shape(1, "#ff0000").add_shape(2, "#ff0000").build()
        )
        target: SwfDocument = (
            SwfTestBuilder().add_shape(5, "#ff0000").add_shape(6, "#ff0000").build()
        )

        # when
        mapping: CharacterMapping = CharacterMatcher(
            source, target, MatchMode.SeparateBuilds
        ).match()

        # then
        assert mapping.pairs == {}
        assert mapping.unmatched_source == [1, 2]
        assert mapping.unmatched_target == [5, 6]

    def test_match_same_lineage_by_id(self) -> None:
        """
        Tests that a reskin edited in FFDec is matched by ids, with its recolored square
        matched and its new square unmatched.
        """

        # given
        source: SwfDocument = TestCharacterMatcher.build_menu(
            TestCharacterMatcher.BASE_IDS
        ).build()
        reskin: SwfDocument = TestCharacterMatcher.build_menu(
            TestCharacterMatcher.BASE_IDS, blue="#00ffff", extra_shape=True
        ).build()

        # when
        mapping: CharacterMapping = CharacterMatcher(
            source, reskin, MatchMode.SameLineage
        ).match()

        # then
        assert mapping.pairs == {
            character_id: character_id
            for character_id in TestCharacterMatcher.BASE_IDS.values()
        }
        assert set(mapping.rules.values()) == {MatchRule.SameId}
        assert mapping.unmatched_target == [30]
        assert mapping.contradictions == {}

    def test_match_same_lineage_reports_contradicting_names(self) -> None:
        """
        Tests that an export name pointing to another character than the id is
        reported.
        """

        # given
        source: SwfDocument = (
            SwfTestBuilder()
            .add_shape(1, "#ff0000")
            .add_sprite(2, [(1, 1, None)])
            .add_sprite(3, [(1, 1, "icon")])
            .export("Menu", 2)
            .build()
        )
        reskin: SwfDocument = (
            SwfTestBuilder()
            .add_shape(1, "#ff0000")
            .add_sprite(2, [(1, 1, None)])
            .add_sprite(3, [(1, 1, "icon")])
            .export("Menu", 3)
            .build()
        )

        # when
        mapping: CharacterMapping = CharacterMatcher(
            source, reskin, MatchMode.SameLineage
        ).match()

        # then
        assert mapping.get_target(2) == 2
        assert mapping.contradictions == {2: 3}
