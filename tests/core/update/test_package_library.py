"""
Copyright (c) Modding Forge
"""

from pathlib import Path

import pytest

from core.update.model.update_bundle import UpdateBundle
from core.update.model.update_file import UpdateFile
from core.update.model.update_package import UpdatePackage
from core.update.package_library import PackageLibrary
from core.update.update_package_file import UpdatePackageFile


class TestPackageLibrary:
    """
    Tests `core.update.package_library.PackageLibrary`.
    """

    @staticmethod
    def write_package(folder: Path, version: str, paths: list[str]) -> Path:
        """
        Writes an update package.

        Args:
            folder (Path): Folder of the library.
            version (str): New version of the mod.
            paths (list[str]): Data paths of the files.

        Returns:
            Path: The package.
        """

        path: Path = folder / f"{version} {len(paths)}.zip"
        UpdatePackageFile.save(
            UpdateBundle(
                package=UpdatePackage(
                    format_version=UpdatePackage.FORMAT_VERSION,
                    tool_version="test",
                    mod_name="Menu",
                    target_version=version,
                    source_versions=["0.1"],
                    files=[
                        UpdateFile(
                            path=file_path,
                            target_sha256=None,
                            target_package_path=None,
                            sources=[],
                        )
                        for file_path in paths
                    ],
                ),
                contents={},
            ),
            path,
        )

        return path

    def test_find(self, tmp_path: Path) -> None:
        """
        Tests that the package with the most files of the reskin is found, and of those
        the latest version, with releases after their pre-releases.
        """

        # given
        menu: str = "interface/menu.swf"
        other: str = "interface/other.swf"
        TestPackageLibrary.write_package(tmp_path, "1.0.0-rc4", [menu, other])
        release: Path = TestPackageLibrary.write_package(
            tmp_path, "1.0.0", [menu, other]
        )
        TestPackageLibrary.write_package(tmp_path, "0.12.2", [menu, other])
        TestPackageLibrary.write_package(tmp_path, "9.0", [menu])
        (tmp_path / "broken.zip").write_bytes(b"broken")

        # when / then
        assert PackageLibrary(tmp_path).find(["Interface/Menu.swf", other]) == release

    def test_find_nothing(self, tmp_path: Path) -> None:
        """
        Tests that a missing folder and packages for other files find nothing.
        """

        # given
        TestPackageLibrary.write_package(tmp_path, "1.0", ["interface/other.swf"])

        # when / then
        for folder in (tmp_path, tmp_path / "missing"):
            with pytest.raises(FileNotFoundError):
                PackageLibrary(folder).find(["interface/menu.swf"])
