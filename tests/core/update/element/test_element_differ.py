"""
Copyright (c) Modding Forge
"""

from typing import Optional

import pytest

from core.swf.character_mapping import CharacterMapping
from core.swf.character_matcher import CharacterMatcher
from core.swf.match_mode import MatchMode
from core.swf.swf_document import SwfDocument
from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.element.element_differ import ElementDiffer
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind
from core.update.element.swf_diff import SwfDiff
from swf_test_builder import SwfTestBuilder


@pytest.mark.usefixtures("java_runtime")
class TestElementDiffer:
    """
    Tests `core.update.element.element_differ.ElementDiffer`.
    """

    STOP_BYTECODE: bytes = bytes([0x07, 0x00])
    """ActionScript bytecode of `stop();`."""

    PLAY_BYTECODE: bytes = bytes([0x06, 0x00])
    """ActionScript bytecode of `play();`."""

    @staticmethod
    def build_menu(
        offset: int = 0,
        color: str = "#ff0000",
        icon: tuple[int, int, int] = (1, 0, 0),
        text: str = "Hello",
        bytecode: bytes = STOP_BYTECODE,
        extra_shape: bool = False,
    ) -> SwfDocument:
        """
        Builds a menu: an exported sprite with a square named "icon", a text field and a
        class script. Ids are shifted by an offset to simulate a renumbering build.

        Args:
            offset (int, optional): Offset added to all ids. Defaults to 0.
            color (str, optional): Color of the square. Defaults to "#ff0000".
            icon (tuple[int, int, int], optional):
                Depth and position (x, y in twips) of the square. Defaults to (1, 0, 0).
            text (str, optional): Text of the text field. Defaults to "Hello".
            bytecode (bytes, optional): Bytecode of the class script. Defaults to stop.
            extra_shape (bool, optional):
                Whether a green square is placed at depth 3. Defaults to False.

        Returns:
            SwfDocument: The file.
        """

        depth, x, y = icon
        children: list[tuple[int, int, Optional[str]]] = [
            (depth, 1 + offset, "icon"),
            (2, 2 + offset, None),
        ]
        builder: SwfTestBuilder = (
            SwfTestBuilder().add_shape(1 + offset, color).add_text(2 + offset, text)
        )
        if extra_shape:
            builder.add_shape(30 + offset, "#00ff00")
            children.append((3, 30 + offset, None))

        return (
            builder.add_sprite(10 + offset, children, {depth: (x, y)})
            .add_class_script(10 + offset, bytecode)
            .export("Menu", 10 + offset)
            .place(1, 10 + offset, "menu")
            .build()
        )

    @staticmethod
    def diff(source: SwfDocument, target: SwfDocument) -> SwfDiff:
        """
        Matches and compares two separately built files.

        Args:
            source (SwfDocument): Old file.
            target (SwfDocument): New file.

        Returns:
            SwfDiff: The changes.
        """

        mapping: CharacterMapping = CharacterMatcher(
            source, target, MatchMode.SeparateBuilds
        ).match()

        return ElementDiffer(source, target, mapping).diff()

    def test_diff_renumbered_identical_files(self) -> None:
        """
        Tests that a renumbered build without changes has no changes.
        """

        # when
        diff: SwfDiff = TestElementDiffer.diff(
            TestElementDiffer.build_menu(), TestElementDiffer.build_menu(offset=100)
        )

        # then
        assert diff.changes == []

    def test_diff_moved_placement(self) -> None:
        """
        Tests that a moved placement changes only the matrix of its slot.
        """

        # when
        diff: SwfDiff = TestElementDiffer.diff(
            TestElementDiffer.build_menu(),
            TestElementDiffer.build_menu(offset=100, icon=(1, 200, 0)),
        )

        # then
        assert len(diff.changes) == 1
        change: ElementChange = diff.changes[0]
        assert change.key == ElementKey(
            kind=ElementKind.Slot, character_id=10, frame=1, depth=1
        )
        assert change.kind == ChangeKind.Changed
        assert list(change.fields) == ["matrix"]
        assert change.label == "Menu frame 1 depth 1 (icon)"

    def test_diff_moved_depth_of_named_instance(self) -> None:
        """
        Tests that a named instance placed at another depth is one changed slot, not a
        removed and an added one.
        """

        # when
        diff: SwfDiff = TestElementDiffer.diff(
            TestElementDiffer.build_menu(),
            TestElementDiffer.build_menu(offset=100, icon=(5, 0, 0)),
        )

        # then
        assert [(change.kind, change.fields) for change in diff.changes] == [
            (
                ChangeKind.Changed,
                {"depth": diff.changes[0].fields["depth"]},
            )
        ]
        assert diff.changes[0].fields["depth"].before == "1"
        assert diff.changes[0].fields["depth"].after == "5"

    def test_diff_recolored_and_added_shapes(self) -> None:
        """
        Tests that a recolored square is a changed character and that an added square is
        an added character with an added slot referencing it.
        """

        # when
        diff: SwfDiff = TestElementDiffer.diff(
            TestElementDiffer.build_menu(),
            TestElementDiffer.build_menu(offset=100, color="#0000ff", extra_shape=True),
        )

        # then
        characters: list[ElementChange] = diff.get_changes(ElementKind.Character)
        assert [(change.key.character_id, change.kind) for change in characters] == [
            (1, ChangeKind.Changed),
            (130, ChangeKind.Added),
        ]
        slots: list[ElementChange] = diff.get_changes(ElementKind.Slot)
        assert len(slots) == 1
        assert slots[0].kind == ChangeKind.Added
        assert slots[0].fields["character"].after == "new:130"

    def test_diff_text(self) -> None:
        """
        Tests that a changed text is compared property by property.
        """

        # when
        diff: SwfDiff = TestElementDiffer.diff(
            TestElementDiffer.build_menu(),
            TestElementDiffer.build_menu(offset=100, text="Goodbye"),
        )

        # then
        assert len(diff.changes) == 1
        assert diff.changes[0].key == ElementKey(kind=ElementKind.Text, character_id=2)
        assert list(diff.changes[0].fields) == ["initialText"]
        assert diff.changes[0].fields["initialText"].after == "Goodbye"

    def test_diff_class_script(self) -> None:
        """
        Tests that changed bytecode of a class script is found.
        """

        # when
        diff: SwfDiff = TestElementDiffer.diff(
            TestElementDiffer.build_menu(),
            TestElementDiffer.build_menu(
                offset=100, bytecode=TestElementDiffer.PLAY_BYTECODE
            ),
        )

        # then
        assert [change.key for change in diff.changes] == [
            ElementKey(kind=ElementKind.ClassScript, character_id=10)
        ]
