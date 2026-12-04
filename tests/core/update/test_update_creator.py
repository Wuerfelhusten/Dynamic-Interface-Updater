"""
Copyright (c) Modding Forge
"""

from typing import Optional

import pytest

from core.update.element.element_kind import ElementKind
from core.update.model.file_handling import FileHandling
from core.update.model.mod_version import ModVersion
from core.update.model.update_bundle import UpdateBundle
from core.update.model.update_file import UpdateFile
from core.update.model.update_package import UpdatePackage
from core.update.update_creator import UpdateCreator
from swf_test_builder import SwfTestBuilder


@pytest.mark.usefixtures("java_runtime")
class TestUpdateCreator:
    """
    Tests `core.update.update_creator.UpdateCreator`.
    """

    @staticmethod
    def build_file(bytecode: bytes, offset: int = 0) -> bytes:
        """
        Builds a file with an exported sprite that has a class script.

        Args:
            bytecode (bytes): Bytecode of the class script.
            offset (int, optional): Offset added to all ids. Defaults to 0.

        Returns:
            bytes: Content of the file.
        """

        return (
            SwfTestBuilder()
            .add_shape(1 + offset, "#ff0000")
            .add_sprite(2 + offset, [(1, 1 + offset, "icon")])
            .add_class_script(2 + offset, bytecode)
            .export("__Packages.test.Menu", 2 + offset)
            .build()
            .to_bytes()
        )

    @staticmethod
    def create(handlings: Optional[dict[str, FileHandling]] = None) -> UpdateBundle:
        """
        Creates a package from two old versions to a new one: `same.swf` is unchanged,
        `menu.swf` changes its class script, `old.swf` is removed and `new.swf` added.

        Args:
            handlings (Optional[dict[str, FileHandling]], optional):
                Handlings of files. Defaults to None.

        Returns:
            UpdateBundle: The package.
        """

        same: bytes = TestUpdateCreator.build_file(bytes([0x07, 0x00]))
        old_menu: bytes = TestUpdateCreator.build_file(bytes([0x07, 0x00]))
        new_menu: bytes = TestUpdateCreator.build_file(bytes([0x06, 0x00]), offset=50)

        return UpdateCreator("test").create(
            "Test Mod",
            [
                ModVersion(
                    version="1.0",
                    files={"same.swf": same, "menu.swf": old_menu, "old.swf": same},
                ),
                ModVersion(
                    version="1.1", files={"same.swf": same, "menu.swf": new_menu}
                ),
            ],
            ModVersion(
                version="2.0",
                files={"same.swf": same, "menu.swf": new_menu, "new.swf": same},
            ),
            handlings,
        )

    def test_create_lists_all_files(self) -> None:
        """
        Tests that new, removed, unchanged and changed files are listed with their old
        versions.
        """

        # when
        package: UpdatePackage = TestUpdateCreator.create().package

        # then
        files: dict[str, UpdateFile] = {file.path: file for file in package.files}
        assert sorted(files) == ["menu.swf", "new.swf", "old.swf", "same.swf"]
        assert package.source_versions == ["1.0", "1.1"]
        assert files["new.swf"].is_new
        assert files["old.swf"].is_removed
        assert all(source.identical for source in files["same.swf"].sources)
        assert [source.identical for source in files["menu.swf"].sources] == [
            False,
            True,
        ]

    def test_create_stores_files_and_changes(self) -> None:
        """
        Tests that the package contains the file versions, the changes, the decompiled
        script with its diff and the summary.
        """

        # when
        bundle: UpdateBundle = TestUpdateCreator.create()

        # then
        menu: UpdateFile = next(
            file for file in bundle.package.files if file.path == "menu.swf"
        )
        assert menu.target_package_path in bundle.contents
        old_source = menu.sources[0]
        assert old_source.package_path in bundle.contents
        assert [change.key.kind for change in old_source.changes] == [
            ElementKind.ClassScript
        ]
        assert len(old_source.scripts) == 1
        script = old_source.scripts[0]
        assert script.old_path is not None and script.new_path is not None
        assert b"stop();" in bundle.contents[script.old_path]
        assert b"play();" in bundle.contents[script.new_path]
        assert b"-stop();" in bundle.contents[script.diff_path]
        assert UpdatePackage.SUMMARY_NAME in bundle.contents

    def test_create_does_not_store_unchanged_versions_twice(self) -> None:
        """
        Tests that an unchanged old version refers to the stored new version.
        """

        # when
        bundle: UpdateBundle = TestUpdateCreator.create()

        # then
        same: UpdateFile = next(
            file for file in bundle.package.files if file.path == "same.swf"
        )
        assert {source.package_path for source in same.sources} == {
            same.target_package_path
        }

    def test_create_stores_file_handlings(self) -> None:
        """
        Tests that excluded and replaced files are marked in the manifest and the
        summary, and other files are merged.
        """

        # when
        bundle: UpdateBundle = TestUpdateCreator.create(
            {"same.swf": FileHandling.Exclude, "menu.swf": FileHandling.Replace}
        )

        # then
        files: dict[str, UpdateFile] = {file.path: file for file in bundle.package.files}
        assert files["same.swf"].handling == FileHandling.Exclude
        assert files["menu.swf"].handling == FileHandling.Replace
        assert files["new.swf"].handling == FileHandling.Merge
        summary: str = bundle.contents[UpdatePackage.SUMMARY_NAME].decode("utf-8")
        assert "Excluded" in summary
        assert "Replaced" in summary

    def test_create_rejects_handling_of_unknown_file(self) -> None:
        """
        Tests that a handling of a file the new version lacks raises a ValueError.
        """

        # when / then
        with pytest.raises(ValueError):
            TestUpdateCreator.create({"old.swf": FileHandling.Exclude})
