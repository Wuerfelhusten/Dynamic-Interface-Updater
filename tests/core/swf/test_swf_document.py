"""
Copyright (c) Modding Forge
"""

import pytest

from core.swf.swf_document import SwfDocument
from core.swf.timeline_placement import TimelinePlacement
from swf_test_builder import SwfTestBuilder


@pytest.mark.usefixtures("java_runtime")
class TestSwfDocument:
    """
    Tests `core.swf.swf_document.SwfDocument`.
    """

    @staticmethod
    def build_document() -> SwfDocument:
        """
        Builds a file with a shape, a sprite that places it and an exported sprite.

        Returns:
            SwfDocument: The file.
        """

        return (
            SwfTestBuilder()
            .add_shape(1, "#ff0000")
            .add_sprite(2, [(1, 1, "icon")])
            .add_sprite(3, [(1, 2, None), (2, 1, None)])
            .export("Menu", 3)
            .place(1, 3, "menu")
            .build()
        )

    def test_to_bytes_keeps_unchanged_file(self) -> None:
        """
        Tests that saving an unchanged file reproduces the loaded bytes.
        """

        # given
        data: bytes = TestSwfDocument.build_document().to_bytes()

        # when
        saved: bytes = SwfDocument.from_bytes(data).to_bytes()

        # then
        assert saved == data

    def test_index(self) -> None:
        """
        Tests that characters, their types, exports and references are indexed.
        """

        # when
        document: SwfDocument = TestSwfDocument.build_document()

        # then
        assert document.character_ids == [1, 2, 3]
        assert document.exports == {"Menu": 3}
        assert document.imports == {}
        assert document.get_type(SwfDocument.ROOT_ID) == SwfDocument.ROOT_TYPE
        assert document.get_type(1) == "DefineShape"
        assert document.get_type(3) == SwfDocument.SPRITE_TYPE
        assert document.get_references(3) == [1, 2]
        assert document.get_references(1) == []
        assert document.is_timeline(SwfDocument.ROOT_ID)
        assert document.is_timeline(2)
        assert not document.is_timeline(1)

    def test_get_type_of_unknown_character(self) -> None:
        """
        Tests that the type of a character that does not exist raises a KeyError.
        """

        # given
        document: SwfDocument = TestSwfDocument.build_document()

        # when / then
        with pytest.raises(KeyError):
            document.get_type(99)

    def test_get_placements(self) -> None:
        """
        Tests that the placements of sprites and of the root timeline are read.
        """

        # given
        document: SwfDocument = TestSwfDocument.build_document()

        # when
        sprite_placements: list[TimelinePlacement] = document.get_placements(3)
        root_placements: list[TimelinePlacement] = document.get_placements(
            SwfDocument.ROOT_ID
        )

        # then
        assert sprite_placements == [
            TimelinePlacement(frame=1, depth=1, character_id=2, instance_name=None),
            TimelinePlacement(frame=1, depth=2, character_id=1, instance_name=None),
        ]
        assert root_placements == [
            TimelinePlacement(frame=1, depth=1, character_id=3, instance_name="menu")
        ]

    def test_get_content_excludes_own_id(self) -> None:
        """
        Tests that equal characters under different ids have equal contents.
        """

        # given
        first: SwfDocument = SwfTestBuilder().add_shape(1, "#ff0000").build()
        second: SwfDocument = SwfTestBuilder().add_shape(7, "#ff0000").build()

        # when / then
        assert first.get_content(1) == second.get_content(7)

    def test_renumber_characters_swaps_ids_and_references(self) -> None:
        """
        Tests that renumbering swaps ids and changes the references, exports and
        placements with them, also after saving.
        """

        # given
        document: SwfDocument = TestSwfDocument.build_document()

        # when
        document.renumber_characters({1: 2, 2: 1, 3: 40})

        # then
        saved: SwfDocument = SwfDocument.from_bytes(document.to_bytes())
        for renumbered in (document, saved):
            assert renumbered.character_ids == [1, 2, 40]
            assert renumbered.exports == {"Menu": 40}
            assert renumbered.get_type(2) == "DefineShape"
            assert renumbered.get_references(40) == [1, 2]
            assert renumbered.get_placements(1)[0].character_id == 2
            assert renumbered.get_placements(SwfDocument.ROOT_ID)[0].character_id == 40

    def test_renumber_characters_keeps_missing_characters_missing(self) -> None:
        """
        Tests that a placement of a character that does not exist stays empty when
        another character gets the missing id.
        """

        # given
        document: SwfDocument = (
            SwfTestBuilder()
            .add_shape(1, "#ff0000")
            .add_sprite(2, [(1, 1, "icon"), (2, 9, None)])
            .build()
        )
        assert document.missing_ids == {9}

        # when
        document.renumber_characters({1: 9})

        # then
        placements: list[TimelinePlacement] = document.get_placements(2)
        assert document.character_ids == [2, 9]
        assert placements[0].character_id == 9
        assert document.missing_ids == {placements[1].character_id}

    @pytest.mark.parametrize(
        "ids, error",
        [({99: 5}, KeyError), ({1: 3}, ValueError)],
    )
    def test_renumber_characters_rejects_invalid_ids(
        self, ids: dict[int, int], error: type[Exception]
    ) -> None:
        """
        Tests that renumbering a missing character or onto a used id fails without
        changing the file.

        Args:
            ids (dict[int, int]): The invalid renumbering.
            error (type[Exception]): The expected error.
        """

        # given
        document: SwfDocument = TestSwfDocument.build_document()

        # when / then
        with pytest.raises(error):
            document.renumber_characters(ids)
        assert document.character_ids == [1, 2, 3]
