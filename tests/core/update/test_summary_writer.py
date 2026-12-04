"""
Copyright (c) Modding Forge
"""

from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange
from core.update.model.update_file import UpdateFile
from core.update.model.update_file_source import UpdateFileSource
from core.update.model.update_package import UpdatePackage
from core.update.summary_writer import SummaryWriter


class TestSummaryWriter:
    """
    Tests `core.update.summary_writer.SummaryWriter`.
    """

    @staticmethod
    def create_package(changes: list[ElementChange]) -> UpdatePackage:
        """
        Creates a package with one file changed from version 1.0.

        Args:
            changes (list[ElementChange]): Changes of the file.

        Returns:
            UpdatePackage: The package.
        """

        return UpdatePackage(
            format_version=UpdatePackage.FORMAT_VERSION,
            tool_version="test",
            mod_name="Test Mod",
            target_version="2.0",
            source_versions=["1.0"],
            files=[
                UpdateFile(
                    path="menu.swf",
                    target_sha256="00",
                    target_package_path="files/menu.swf/2.0.swf",
                    sources=[
                        UpdateFileSource(
                            version="1.0",
                            sha256="01",
                            package_path="files/menu.swf/1.0.swf",
                            identical=False,
                            changes=changes,
                        )
                    ],
                )
            ],
        )

    @staticmethod
    def create_slot_change(
        frame: int, depth: int, before: str, after: str
    ) -> ElementChange:
        """
        Creates the change of the matrix of a slot of the timeline "Menu".

        Args:
            frame (int): Frame of the slot.
            depth (int): Depth of the slot.
            before (str): Old matrix.
            after (str): New matrix.

        Returns:
            ElementChange: The change.
        """

        return ElementChange(
            key=ElementKey(
                kind=ElementKind.Slot, character_id=10, frame=frame, depth=depth
            ),
            kind=ChangeKind.Changed,
            label=f"Menu frame {frame} depth {depth}",
            fields={"matrix": FieldChange(before=before, after=after)},
        )

    def test_render_groups_consecutive_frames(self) -> None:
        """
        Tests that equal slot changes of consecutive frames are listed once, also when
        changes of other depths lie between them.
        """

        # given
        changes: list[ElementChange] = []
        for frame in (1, 2, 3):
            changes.append(
                TestSummaryWriter.create_slot_change(frame, 1, "A(x=1)", "A(x=2)")
            )
            changes.append(
                TestSummaryWriter.create_slot_change(frame, 2, "A(x=5)", "A(x=6)")
            )

        # when
        summary: str = SummaryWriter.render(TestSummaryWriter.create_package(changes))

        # then
        assert "`Menu frames 1–3 depth 1`" in summary
        assert "`Menu frames 1–3 depth 2`" in summary
        assert "frame 2 " not in summary

    def test_render_shows_changed_parts_of_structures(self) -> None:
        """
        Tests that only the differing parts of structured values are listed.
        """

        # given
        change: ElementChange = TestSummaryWriter.create_slot_change(
            1,
            1,
            "MATRIX(scaleX=1.0,translateX=0,filters=[A(x=1)])",
            "MATRIX(scaleX=1.0,translateX=40,filters=[A(x=1)])",
        )

        # when
        summary: str = SummaryWriter.render(TestSummaryWriter.create_package([change]))

        # then
        assert "matrix: translateX `0` → `40`" in summary
        assert "scaleX" not in summary
