"""
Copyright (c) Modding Forge
"""

from pathlib import Path

import pytest

from core.mod.mod_contents import ModContents
from core.mod.mod_loader import ModLoader
from core.mod.mod_output_writer import ModOutputWriter
from core.update.model.file_update_result import FileUpdateResult
from core.update.model.file_update_status import FileUpdateStatus
from core.update.model.update_result import UpdateResult


class TestModOutputWriter:
    """
    Tests `core.mod.mod_output_writer.ModOutputWriter`.
    """

    @staticmethod
    def load_reskin(root: Path) -> ModContents:
        """
        Creates and reads a reskin folder with a `Data` folder, two SWF files and a
        texture.

        Args:
            root (Path): Folder to create the reskin in.

        Returns:
            ModContents: The reskin.
        """

        interface: Path = root / "Reskin" / "Data" / "interface"
        interface.mkdir(parents=True)
        (interface / "racesex_menu.swf").write_bytes(b"old menu")
        (interface / "bottombar.swf").write_bytes(b"old bar")
        (root / "Reskin" / "Data" / "a.dds").write_bytes(b"dds")

        return ModLoader().load(root / "Reskin")

    def test_write_updated_and_moved_files(self, tmp_path: Path) -> None:
        """
        Tests that the output has the reskin's files, updated files at their places and
        moved files at their new places only.
        """

        # given
        reskin: ModContents = TestModOutputWriter.load_reskin(tmp_path)
        result = UpdateResult(
            files=[
                FileUpdateResult(
                    path="interface/racesex_menu.swf", status=FileUpdateStatus.Updated
                ),
                FileUpdateResult(
                    path="interface/bottombar.swf",
                    status=FileUpdateStatus.Replaced,
                    output_path="interface/skyui/bottombar.swf",
                ),
            ],
            outputs={
                "interface/racesex_menu.swf": b"new menu",
                "interface/skyui/bottombar.swf": b"new bar",
            },
        )
        output: Path = tmp_path / "Output"

        # when
        ModOutputWriter.write(reskin, result, output)

        # then
        data: Path = output / "Data"
        assert (data / "interface" / "racesex_menu.swf").read_bytes() == b"new menu"
        assert (
            data / "interface" / "skyui" / "bottombar.swf"
        ).read_bytes() == b"new bar"
        assert not (data / "interface" / "bottombar.swf").exists()
        assert (data / "a.dds").read_bytes() == b"dds"

    def test_write_into_reskin_folder(self, tmp_path: Path) -> None:
        """
        Tests that the reskin's own folder is refused as output.
        """

        # given
        reskin: ModContents = TestModOutputWriter.load_reskin(tmp_path)

        # when / then
        with pytest.raises(ValueError):
            ModOutputWriter.write(
                reskin, UpdateResult(files=[], outputs={}), tmp_path / "Reskin"
            )
