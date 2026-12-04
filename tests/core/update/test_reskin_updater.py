"""
Copyright (c) Modding Forge
"""

from typing import Optional

import jpype
import pytest

from core.swf.swf_document import SwfDocument
from core.update.merge.conflict_choice import ConflictChoice
from core.update.merge.merge_outcome import MergeOutcome
from core.update.merge.merge_policy import MergePolicy
from core.update.model.file_update_result import FileUpdateResult
from core.update.model.file_handling import FileHandling
from core.update.model.file_update_status import FileUpdateStatus
from core.update.model.mod_version import ModVersion
from core.update.model.update_bundle import UpdateBundle
from core.update.model.update_result import UpdateResult
from core.update.reskin_updater import ReskinUpdater
from core.update.update_creator import UpdateCreator
from swf_test_builder import SwfTestBuilder


@pytest.mark.usefixtures("java_runtime")
class TestReskinUpdater:
    """
    Tests `core.update.reskin_updater.ReskinUpdater`.
    """

    PATH: str = "interface/menu.swf"
    """Path of the test file in the mod."""

    @staticmethod
    def build_menu(
        offset: int = 0,
        color: str = "#ff0000",
        icon: tuple[int, int, int] = (1, 0, 0),
        text: str = "Hello",
        extra_depth: Optional[int] = None,
    ) -> bytes:
        """
        Builds a menu: an exported sprite with a square named "icon" and a text field,
        optionally with a green square named "extra".

        Args:
            offset (int, optional): Offset added to all ids, like a Flash build.
                Defaults to 0.
            color (str, optional): Color of the icon. Defaults to "#ff0000".
            icon (tuple[int, int, int], optional):
                Depth and position (x, y in twips) of the icon. Defaults to (1, 0, 0).
            text (str, optional): Text of the text field. Defaults to "Hello".
            extra_depth (Optional[int], optional):
                Depth of the green square; None leaves it out. Defaults to None.

        Returns:
            bytes: Content of the file.
        """

        depth, x, y = icon
        children: list[tuple[int, int, Optional[str]]] = [
            (depth, 1 + offset, "icon"),
            (5, 2 + offset, None),
        ]
        builder: SwfTestBuilder = (
            SwfTestBuilder().add_shape(1 + offset, color).add_text(2 + offset, text)
        )
        if extra_depth is not None:
            builder.add_shape(30 + offset, "#00ff00")
            children.append((extra_depth, 30 + offset, "extra"))

        return (
            builder.add_sprite(10 + offset, children, {depth: (x, y)})
            .export("Menu", 10 + offset)
            .place(1, 10 + offset, "menu")
            .build()
            .to_bytes()
        )

    @staticmethod
    def create_bundle(
        old: list[tuple[str, bytes]],
        new: bytes,
        handling: FileHandling = FileHandling.Merge,
    ) -> UpdateBundle:
        """
        Creates an update package for the test file.

        Args:
            old (list[tuple[str, bytes]]): Old versions with the file's content.
            new (bytes): Content of the new version.
            handling (FileHandling, optional):
                Handling of the file. Defaults to FileHandling.Merge.

        Returns:
            UpdateBundle: The package.
        """

        return UpdateCreator("test").create(
            "Test Mod",
            [
                ModVersion(version=version, files={TestReskinUpdater.PATH: data})
                for version, data in old
            ],
            ModVersion(version="2.0", files={TestReskinUpdater.PATH: new}),
            {TestReskinUpdater.PATH: handling},
        )

    @staticmethod
    def update(
        bundle: UpdateBundle, reskin: bytes, policy: Optional[MergePolicy] = None
    ) -> tuple[FileUpdateResult, Optional[bytes]]:
        """
        Updates the test file of a reskin.

        Args:
            bundle (UpdateBundle): The package.
            reskin (bytes): Content of the reskin's file.
            policy (Optional[MergePolicy], optional): Policy. Defaults to update wins.

        Returns:
            tuple[FileUpdateResult, Optional[bytes]]: The result and the new content.
        """

        result: UpdateResult = ReskinUpdater(bundle, policy or MergePolicy()).update(
            {TestReskinUpdater.PATH: reskin}
        )

        return result.files[0], result.outputs.get(TestReskinUpdater.PATH)

    @staticmethod
    def get_slot(document: SwfDocument, name: str) -> jpype.JObject:
        """
        Gets the display state of a named instance in the exported menu.

        Args:
            document (SwfDocument): A file built by `build_menu()`.
            name (str): The instance name.

        Returns:
            jpype.JObject: The state (`DepthState`).
        """

        layers: jpype.JObject = (
            document.get_timeline(document.exports["Menu"]).getFrame(0).layers
        )
        for depth in layers.keySet():
            state: jpype.JObject = layers.get(depth)
            if state.instanceName is not None and str(state.instanceName) == name:
                return state

        raise KeyError(name)

    def test_update_keeps_reskin_and_applies_update(self) -> None:
        """
        Tests that the update's move of the icon and its new square reach a reskin that
        recolored the icon, which stays recolored.
        """

        # given
        base: bytes = TestReskinUpdater.build_menu()
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", base)],
            TestReskinUpdater.build_menu(offset=100, icon=(1, 200, 0), extra_depth=3),
        )
        reskin: bytes = TestReskinUpdater.build_menu(color="#0000ff")

        # when
        result, output = TestReskinUpdater.update(bundle, reskin)

        # then
        assert result.status == FileUpdateStatus.Updated
        assert result.base_version == "1.0"
        assert result.failures == []
        assert result.unverified == []
        assert output is not None
        written: SwfDocument = SwfDocument.from_bytes(output)
        reskin_document: SwfDocument = SwfDocument.from_bytes(reskin)
        icon: jpype.JObject = TestReskinUpdater.get_slot(written, "icon")
        assert int(icon.matrix.translateX) == 200
        assert written.get_content(int(icon.characterId)) == (
            reskin_document.get_content(1)
        )
        extra: jpype.JObject = TestReskinUpdater.get_slot(written, "extra")
        assert written.get_type(int(extra.characterId)) == "DefineShape"

    def test_update_gives_reskin_the_ids_of_new_version(self) -> None:
        """
        Tests that the updated reskin has the character ids of the new version, its
        own characters included, while the reskin's own character keeps its id.
        """

        # given
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", TestReskinUpdater.build_menu())],
            TestReskinUpdater.build_menu(offset=100, extra_depth=3),
        )
        reskin_document: SwfDocument = SwfDocument.from_bytes(
            TestReskinUpdater.build_menu(color="#0000ff")
        )
        own_shape: jpype.JObject = (
            SwfTestBuilder().add_shape(50, "#ffff00").build().get_tag(50).cloneTag()
        )
        own_shape.setSwf(reskin_document.swf, True)
        reskin_document.swf.addTag(0, own_shape)

        # when
        _, output = TestReskinUpdater.update(bundle, reskin_document.to_bytes())

        # then
        assert output is not None
        written: SwfDocument = SwfDocument.from_bytes(output)
        assert written.character_ids == [50, 101, 102, 110, 130]
        assert written.exports == {"Menu": 110}

    def test_update_of_updated_reskin_follows_renumbered_versions(self) -> None:
        """
        Tests that a reskin updated over a version that changed all ids is updated
        again by the next version as if it was based on that version.
        """

        # given
        first: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", TestReskinUpdater.build_menu())],
            TestReskinUpdater.build_menu(offset=100),
        )
        second: UpdateBundle = UpdateCreator("test").create(
            "Test Mod",
            [
                ModVersion(
                    version="2.0",
                    files={TestReskinUpdater.PATH: TestReskinUpdater.build_menu(100)},
                )
            ],
            ModVersion(
                version="3.0",
                files={
                    TestReskinUpdater.PATH: TestReskinUpdater.build_menu(
                        offset=200, text="Goodbye"
                    )
                },
            ),
        )
        _, first_output = TestReskinUpdater.update(
            first, TestReskinUpdater.build_menu(color="#0000ff")
        )
        assert first_output is not None

        # when
        result, output = TestReskinUpdater.update(second, first_output)

        # then
        assert result.status == FileUpdateStatus.Updated
        assert result.base_version == "2.0"
        assert result.base_score is not None and result.base_score > 0.5
        assert result.unmatched_base == []
        assert result.reskin_changes == 1
        assert output is not None
        written: SwfDocument = SwfDocument.from_bytes(output)
        assert written.character_ids == [201, 202, 210]
        assert written.get_content(201) == SwfDocument.from_bytes(
            first_output
        ).get_content(101)

    def test_update_twice_finds_reskin_updated(self) -> None:
        """
        Tests that updating an updated reskin again recognizes it as based on the new
        version and leaves it unchanged.
        """

        # given
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", TestReskinUpdater.build_menu())],
            TestReskinUpdater.build_menu(offset=100, icon=(1, 200, 0), extra_depth=3),
        )
        _, first_output = TestReskinUpdater.update(
            bundle, TestReskinUpdater.build_menu(color="#0000ff")
        )
        assert first_output is not None

        # when
        result, output = TestReskinUpdater.update(bundle, first_output)

        # then
        assert result.status == FileUpdateStatus.AlreadyUpdated
        assert result.base_version == "2.0"
        assert output is None

    def test_update_replaces_unchanged_file(self) -> None:
        """
        Tests that a file equal to an old version is replaced by the new version.
        """

        # given
        base: bytes = TestReskinUpdater.build_menu()
        new: bytes = TestReskinUpdater.build_menu(offset=100, text="Goodbye")
        bundle: UpdateBundle = TestReskinUpdater.create_bundle([("1.0", base)], new)

        # when
        result, output = TestReskinUpdater.update(bundle, base)

        # then
        assert result.status == FileUpdateStatus.Replaced
        assert output == new

    @pytest.mark.parametrize(
        "choice, expected_x",
        [(ConflictChoice.Update, 200), (ConflictChoice.Reskin, 50)],
    )
    def test_update_decides_conflicts_by_policy(
        self, choice: ConflictChoice, expected_x: int
    ) -> None:
        """
        Tests that an icon moved differently by update and reskin follows the policy.
        """

        # given
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", TestReskinUpdater.build_menu())],
            TestReskinUpdater.build_menu(offset=100, icon=(1, 200, 0)),
        )
        reskin: bytes = TestReskinUpdater.build_menu(icon=(1, 50, 0))

        # when
        result, output = TestReskinUpdater.update(
            bundle, reskin, MergePolicy(default=choice)
        )

        # then
        assert [decision.outcome.is_conflict for decision in result.decisions] == [True]
        written: SwfDocument = SwfDocument.from_bytes(output or reskin)
        assert (
            int(TestReskinUpdater.get_slot(written, "icon").matrix.translateX)
            == expected_x
        )

    def test_update_detects_base_version(self) -> None:
        """
        Tests that a reskin is merged from the old version it is based on.
        """

        # given
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [
                ("1.0", TestReskinUpdater.build_menu()),
                ("1.1", TestReskinUpdater.build_menu(text="Hello!")),
            ],
            TestReskinUpdater.build_menu(offset=100, text="Hello!", icon=(1, 200, 0)),
        )
        reskin: bytes = TestReskinUpdater.build_menu(color="#0000ff", text="Hello!")

        # when
        result, _ = TestReskinUpdater.update(bundle, reskin)

        # then
        assert result.base_version == "1.1"
        assert [decision.field for decision in result.decisions] == ["matrix"]

    def test_update_moves_instance_onto_depth_of_new_instance(self) -> None:
        """
        Tests that an instance moved to another depth leaves its depth to an instance
        the update adds there.
        """

        # given
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", TestReskinUpdater.build_menu())],
            TestReskinUpdater.build_menu(offset=100, icon=(3, 0, 0), extra_depth=1),
        )
        reskin: bytes = TestReskinUpdater.build_menu(color="#0000ff")

        # when
        result, output = TestReskinUpdater.update(bundle, reskin)

        # then
        assert result.failures == []
        assert result.unverified == []
        assert output is not None
        written: SwfDocument = SwfDocument.from_bytes(output)
        assert int(TestReskinUpdater.get_slot(written, "icon").depth) == 3
        assert int(TestReskinUpdater.get_slot(written, "extra").depth) == 1

    def test_update_reports_files_outside_the_update(self) -> None:
        """
        Tests that files the package does not contain are kept and reported.
        """

        # given
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", TestReskinUpdater.build_menu())], TestReskinUpdater.build_menu()
        )

        # when
        result: UpdateResult = ReskinUpdater(bundle, MergePolicy()).update(
            {"interface/other.swf": b"FWS"}
        )

        # then
        assert result.files[0].status == FileUpdateStatus.NotInUpdate
        assert result.outputs == {}

    def test_update_merges_different_parts_of_a_matrix(self) -> None:
        """
        Tests that the update's horizontal move and the reskin's vertical move of the
        icon both reach the result.
        """

        # given
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", TestReskinUpdater.build_menu())],
            TestReskinUpdater.build_menu(offset=100, icon=(1, 200, 0)),
        )
        reskin: bytes = TestReskinUpdater.build_menu(icon=(1, 0, 60))

        # when
        result, output = TestReskinUpdater.update(bundle, reskin)

        # then
        assert [(d.outcome, d.parts) for d in result.decisions] == [
            (MergeOutcome.Applied, ["translateX"])
        ]
        assert result.unverified == []
        assert output is not None
        matrix: jpype.JObject = TestReskinUpdater.get_slot(
            SwfDocument.from_bytes(output), "icon"
        ).matrix
        assert (int(matrix.translateX), int(matrix.translateY)) == (200, 60)

    @pytest.mark.parametrize(
        "handling, expected_status, expects_new",
        [
            (FileHandling.Exclude, FileUpdateStatus.Excluded, False),
            (FileHandling.Replace, FileUpdateStatus.ForcedReplaced, True),
        ],
    )
    def test_update_follows_file_handling(
        self,
        handling: FileHandling,
        expected_status: FileUpdateStatus,
        expects_new: bool,
    ) -> None:
        """
        Tests that an excluded file keeps the reskin's version and a replaced file gets
        the new version, without merging.
        """

        # given
        base: bytes = TestReskinUpdater.build_menu()
        new: bytes = TestReskinUpdater.build_menu(offset=100, text="Goodbye")
        reskin: bytes = TestReskinUpdater.build_menu(color="#0000ff")
        bundle: UpdateBundle = TestReskinUpdater.create_bundle(
            [("1.0", base)], new, handling
        )

        # when
        result, output = TestReskinUpdater.update(bundle, reskin)

        # then
        assert result.status == expected_status
        assert result.decisions == []
        assert output == (new if expects_new else reskin)
