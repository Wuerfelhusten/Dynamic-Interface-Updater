"""
Copyright (c) Modding Forge
"""

from argparse import ArgumentParser
from pathlib import Path
from typing import Optional

import pytest

from cli.command_line import CommandLine
from swf_test_builder import SwfTestBuilder


@pytest.mark.usefixtures("java_runtime")
class TestCommandLine:
    """
    Tests `cli.command_line.CommandLine`.
    """

    @staticmethod
    def build_menu(offset: int, x: int, color: str = "#ff0000") -> bytes:
        """
        Builds a menu with an exported sprite placing a square named "icon".

        Args:
            offset (int): Offset added to all ids.
            x (int): Horizontal position of the icon, in twips.
            color (str, optional): Color of the icon. Defaults to "#ff0000".

        Returns:
            bytes: Content of the file.
        """

        return (
            SwfTestBuilder()
            .add_shape(1 + offset, color)
            .add_sprite(10 + offset, [(1, 1 + offset, "icon")], {1: (x, 0)})
            .export("Menu", 10 + offset)
            .place(1, 10 + offset, "menu")
            .build()
            .to_bytes()
        )

    @staticmethod
    def write_mod(folder: Path, data: bytes) -> Path:
        """
        Writes a mod folder with a menu.

        Args:
            folder (Path): The mod folder.
            data (bytes): Content of the menu.

        Returns:
            Path: The mod folder.
        """

        (folder / "interface").mkdir(parents=True)
        (folder / "interface" / "menu.swf").write_bytes(data)

        return folder

    @staticmethod
    def run(*arguments: str) -> int:
        """
        Runs DIU's command line without shutting the shared virtual machine down.

        Args:
            *arguments (str): The arguments.

        Returns:
            int: The exit code.
        """

        parser = ArgumentParser()
        CommandLine.add_commands(parser)

        return CommandLine("test").run(
            parser.parse_args(list(arguments)), shutdown=False
        )

    @pytest.mark.parametrize(
        "value, expected",
        [
            ("mods/OpenRaceMenu.zip@0.9.6", (Path("mods/OpenRaceMenu.zip"), "0.9.6")),
            ("mods/OpenRaceMenu-0.9.6.zip", (Path("mods/OpenRaceMenu-0.9.6.zip"), None)),
            ("C:/mods/a@b/menu.swf", (Path("C:/mods/a@b/menu.swf"), None)),
        ],
    )
    def test_parse_input(self, value: str, expected: tuple[Path, Optional[str]]) -> None:
        """
        Tests that versions are split from paths only at a last `@` outside folders.
        """

        # when / then
        assert CommandLine.parse_input(value) == expected

    def test_create_and_apply(self, tmp_path: Path) -> None:
        """
        Tests creating a package and applying it: the exit code is 0 if nothing is left to
        do, 1 if a change of the reskin gave way, and 2 if nothing was written.
        """

        # given
        old: Path = TestCommandLine.write_mod(
            tmp_path / "Menu 1.0", TestCommandLine.build_menu(0, 0)
        )
        new: Path = TestCommandLine.write_mod(
            tmp_path / "Menu 2.0", TestCommandLine.build_menu(100, 200)
        )
        recolored: Path = TestCommandLine.write_mod(
            tmp_path / "Recolored", TestCommandLine.build_menu(0, 0, "#0000ff")
        )
        moved: Path = TestCommandLine.write_mod(
            tmp_path / "Moved", TestCommandLine.build_menu(0, 50)
        )
        package: Path = tmp_path / "update.zip"

        # when
        created: int = TestCommandLine.run(
            "create-update", "--old", str(old), "--new", str(new), "-o", str(package)
        )
        clean: int = TestCommandLine.run(
            "apply-update", str(package), str(recolored), "-o", str(tmp_path / "Out 1")
        )
        conflicting: int = TestCommandLine.run(
            "apply-update",
            str(package),
            str(moved),
            "-o",
            str(tmp_path / "Out 2"),
            "--conflicts",
            "update",
        )
        (recolored / "interface" / "menu.swf").write_bytes(b"broken")
        failed: int = TestCommandLine.run(
            "apply-update", str(package), str(recolored), "-o", str(tmp_path / "Out 3")
        )

        # then
        assert created == CommandLine.EXIT_CLEAN
        assert package.is_file()
        assert clean == CommandLine.EXIT_CLEAN
        assert (tmp_path / "Out 1" / "interface" / "menu.swf").is_file()
        assert (tmp_path / "Out 1 (DIU report).html").is_file()
        assert conflicting == CommandLine.EXIT_CHECK
        assert (tmp_path / "Out 2" / "interface" / "menu.swf").is_file()
        assert failed == CommandLine.EXIT_ERRORS
        assert not (tmp_path / "Out 3").exists()
        assert (tmp_path / "Out 3 (DIU report).html").is_file()

    def test_create_without_version(self, tmp_path: Path) -> None:
        """
        Tests that an input without a readable version ends with the error exit code.
        """

        # given
        old: Path = TestCommandLine.write_mod(
            tmp_path / "Menu", TestCommandLine.build_menu(0, 0)
        )

        # when
        code: int = TestCommandLine.run(
            "create-update",
            "--old",
            str(old),
            "--new",
            str(old) + "@2.0",
            "-o",
            str(tmp_path / "update.zip"),
        )

        # then
        assert code == CommandLine.EXIT_ERRORS
