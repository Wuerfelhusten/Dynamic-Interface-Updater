"""
Copyright (c) Modding Forge
"""

import zipfile
from pathlib import Path

import pytest

from core.mod.mod_contents import ModContents
from core.mod.mod_loader import ModLoader


class TestModLoader:
    """
    Tests `core.mod.mod_loader.ModLoader`.
    """

    @staticmethod
    def create_folder(root: Path) -> Path:
        """
        Creates a mod folder with a `Data` folder, two SWF files and a texture.

        Args:
            root (Path): Folder to create the mod in.

        Returns:
            Path: The mod folder.
        """

        folder: Path = root / "My Reskin 1.2"
        interface: Path = folder / "Data" / "Interface"
        (interface / "SkyUI").mkdir(parents=True)
        (interface / "RaceSex_Menu.swf").write_bytes(b"menu")
        (interface / "SkyUI" / "bottombar.swf").write_bytes(b"bar")
        (folder / "Data" / "textures").mkdir()
        (folder / "Data" / "textures" / "a.dds").write_bytes(b"dds")

        return folder

    def test_load_folder(self, tmp_path: Path) -> None:
        """
        Tests that SWF files of a folder are found by their data paths, with the
        version read from the folder's name.
        """

        # given
        folder: Path = TestModLoader.create_folder(tmp_path)

        # when
        mod: ModContents = ModLoader().load(folder)

        # then
        assert mod.version == "1.2"
        assert mod.files == {
            "interface/racesex_menu.swf": b"menu",
            "interface/skyui/bottombar.swf": b"bar",
        }
        assert (
            mod.locations["interface/racesex_menu.swf"].relative_path
            == "Data/Interface/RaceSex_Menu.swf"
        )

    def test_load_zip(self, tmp_path: Path) -> None:
        """
        Tests that SWF files of a zip archive are read.
        """

        # given
        archive_path: Path = tmp_path / "OpenRaceMenu-0.9.6-beta.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("interface/racesex_menu.swf", b"menu")
        loader = ModLoader()

        # when
        mod: ModContents = loader.load(archive_path)

        # then
        assert mod.version == "0.9.6-beta"
        assert mod.files == {"interface/racesex_menu.swf": b"menu"}
        assert mod.folder is not None and mod.folder.is_dir()
        loader.clean()
        assert not mod.folder.exists()

    def test_load_swf_with_given_version(self, tmp_path: Path) -> None:
        """
        Tests that a single SWF file is read with a given version.
        """

        # given
        swf_path: Path = tmp_path / "interface" / "racesex_menu.swf"
        swf_path.parent.mkdir()
        swf_path.write_bytes(b"menu")

        # when
        mod: ModContents = ModLoader().load(swf_path, "2.0")

        # then
        assert mod.version == "2.0"
        assert mod.files == {"interface/racesex_menu.swf": b"menu"}
        assert mod.folder is None

    def test_load_unsupported_file(self, tmp_path: Path) -> None:
        """
        Tests that files that are no mods raise a ValueError.
        """

        # given
        text_file: Path = tmp_path / "readme.txt"
        text_file.write_text("text", "utf-8")

        # when / then
        with pytest.raises(ValueError):
            ModLoader().load(text_file)
