"""
Copyright (c) Modding Forge
"""

from typing import Optional

import pytest

from core.update.merge.merge_outcome import MergeOutcome
from core.update.merge.merge_policy import MergePolicy
from core.update.model.mod_version import ModVersion
from core.update.model.update_bundle import UpdateBundle
from core.update.model.update_result import UpdateResult
from core.update.report.file_report import FileReport
from core.update.report.html_report_writer import HtmlReportWriter
from core.update.report.markdown_report_writer import MarkdownReportWriter
from core.update.report.update_report import UpdateReport
from core.update.report.update_report_builder import UpdateReportBuilder
from core.update.reskin_updater import ReskinUpdater
from core.update.update_creator import UpdateCreator
from swf_test_builder import SwfTestBuilder


@pytest.mark.usefixtures("java_runtime")
class TestUpdateReport:
    """
    Tests `core.update.report.update_report_builder.UpdateReportBuilder` with the
    `MarkdownReportWriter` and the `HtmlReportWriter`.
    """

    PATH: str = "interface/menu.swf"
    """Path of the test file in the mod."""

    @staticmethod
    def build_menu(
        offset: int = 0,
        color: str = "#ff0000",
        bytecode: bytes = bytes([0x07, 0x00]),
        extra: bool = False,
    ) -> bytes:
        """
        Builds a menu: an exported sprite with a square named "icon" <&> and a class
        script, optionally with a green square named "extra".

        Args:
            offset (int, optional): Offset added to all ids. Defaults to 0.
            color (str, optional): Color of the icon. Defaults to "#ff0000".
            bytecode (bytes, optional): Bytecode of the class script. Defaults to stop.
            extra (bool, optional): Whether the green square is placed. Defaults to
                False.

        Returns:
            bytes: Content of the file.
        """

        children: list[tuple[int, int, Optional[str]]] = [(1, 1 + offset, "icon")]
        builder: SwfTestBuilder = SwfTestBuilder().add_shape(1 + offset, color)
        if extra:
            builder.add_shape(30 + offset, "#00ff00")
            children.append((2, 30 + offset, "extra"))

        return (
            builder.add_sprite(10 + offset, children)
            .add_class_script(10 + offset, bytecode)
            .export("Menu<&>", 10 + offset)
            .place(1, 10 + offset, "menu")
            .build()
            .to_bytes()
        )

    @staticmethod
    def create_report() -> UpdateReport:
        """
        Updates a reskin whose class script conflicts with the update's, which also adds
        a square.

        Returns:
            UpdateReport: The report.
        """

        bundle: UpdateBundle = UpdateCreator("test").create(
            "Test Mod",
            [
                ModVersion(
                    version="1.0",
                    files={TestUpdateReport.PATH: TestUpdateReport.build_menu()},
                )
            ],
            ModVersion(
                version="2.0",
                files={
                    TestUpdateReport.PATH: TestUpdateReport.build_menu(
                        offset=100, bytecode=bytes([0x06, 0x00]), extra=True
                    )
                },
            ),
        )
        reskin: bytes = TestUpdateReport.build_menu(
            color="#0000ff", bytecode=bytes([0x04, 0x00])
        )
        result: UpdateResult = ReskinUpdater(bundle, MergePolicy()).update(
            {TestUpdateReport.PATH: reskin, "interface/other.swf": b"FWS"}
        )

        return UpdateReportBuilder.build(bundle, result, "test")

    def test_build(self) -> None:
        """
        Tests that the report lists the conflict, the part to restyle, the script with
        both diffs and the file outside the update.
        """

        # when
        report: UpdateReport = TestUpdateReport.create_report()

        # then
        files: dict[str, FileReport] = {file.path: file for file in report.files}
        menu: FileReport = files[TestUpdateReport.PATH]
        assert report.conflict_count == 1
        assert report.problem_count == 0
        assert [item.type for item in menu.restyle] == ["DefineShape"]
        assert len(menu.scripts) == 1
        assert menu.scripts[0].outcome == MergeOutcome.ConflictUpdate
        assert "+play();" in menu.scripts[0].update_diff
        assert menu.scripts[0].reskin_diff is not None
        assert "+nextFrame();" in menu.scripts[0].reskin_diff
        assert files["interface/other.swf"].applied == []

    def test_render_markdown(self) -> None:
        """
        Tests that the Markdown report contains the sections and the conflict id.
        """

        # given
        report: UpdateReport = TestUpdateReport.create_report()

        # when
        markdown: str = MarkdownReportWriter.render(report)

        # then
        assert markdown.startswith("# Test Mod: reskin updated to 2.0")
        assert "### Conflicts (1)" in markdown
        assert "### New parts to restyle (1)" in markdown
        conflict_id: Optional[str] = report.files[0].conflicts[0].conflict_id
        assert conflict_id is not None and conflict_id in markdown
        assert "```diff" in markdown

    def test_render_html_escapes(self) -> None:
        """
        Tests that the HTML report escapes names and colors diffs.
        """

        # given
        report: UpdateReport = TestUpdateReport.create_report()

        # when
        html: str = HtmlReportWriter.render(report)

        # then
        assert html.startswith("<!DOCTYPE html>")
        assert "Menu<&>" not in html
        assert "Menu&lt;&amp;&gt;" in html
        assert '<span class="add">+play();</span>' in html
