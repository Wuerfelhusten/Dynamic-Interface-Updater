"""
Copyright (c) Modding Forge
"""

from pathlib import Path

import pytest

from core.update.model.update_bundle import UpdateBundle
from core.update.model.update_file import UpdateFile
from core.update.model.update_package import UpdatePackage
from core.update.update_package_file import UpdatePackageFile


class TestUpdatePackageFile:
    """
    Tests `core.update.update_package_file.UpdatePackageFile`.
    """

    BUNDLE: UpdateBundle = UpdateBundle(
        package=UpdatePackage(
            format_version=UpdatePackage.FORMAT_VERSION,
            tool_version="test",
            mod_name="Test Mod",
            target_version="2.0",
            source_versions=[],
            files=[
                UpdateFile(
                    path="interface/menu.swf",
                    target_sha256="00",
                    target_package_path="files/interface/menu.swf/2.0.swf",
                    sources=[],
                )
            ],
        ),
        contents={
            "files/interface/menu.swf/2.0.swf": b"FWS",
            UpdatePackage.SUMMARY_NAME: b"# Test",
        },
    )
    """A small package."""

    @pytest.mark.parametrize("name", ["package", "package.zip"])
    def test_save_and_load(self, tmp_path: Path, name: str) -> None:
        """
        Tests that a package saved as folder or zip file is loaded unchanged.
        """

        # given
        path: Path = tmp_path / name

        # when
        UpdatePackageFile.save(TestUpdatePackageFile.BUNDLE, path)
        loaded: UpdateBundle = UpdatePackageFile.load(path)

        # then
        assert loaded == TestUpdatePackageFile.BUNDLE

    def test_load_without_manifest(self, tmp_path: Path) -> None:
        """
        Tests that loading a folder without manifest raises a FileNotFoundError.
        """

        # given
        (tmp_path / "SUMMARY.md").write_text("# Test", "utf-8")

        # when / then
        with pytest.raises(FileNotFoundError):
            UpdatePackageFile.load(tmp_path)

    def test_load_rejects_newer_format(self, tmp_path: Path) -> None:
        """
        Tests that loading a package of a newer format raises a ValueError.
        """

        # given
        package: UpdatePackage = TestUpdatePackageFile.BUNDLE.package.model_copy(
            update={"format_version": UpdatePackage.FORMAT_VERSION + 1}
        )
        UpdatePackageFile.save(
            TestUpdatePackageFile.BUNDLE.model_copy(update={"package": package}),
            tmp_path,
        )

        # when / then
        with pytest.raises(ValueError):
            UpdatePackageFile.load(tmp_path)
