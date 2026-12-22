"""
Copyright (c) Modding Forge
"""

import logging
from argparse import ArgumentParser, Namespace, _SubParsersAction
from pathlib import Path
from typing import Optional

from cutleast_core_lib.core.utilities.exe_info import get_current_path

from core.java.java_runtime import JavaRuntime
from core.update.merge.conflict_choice import ConflictChoice
from core.update.merge.merge_policy import MergePolicy
from core.update.model.file_handling import FileHandling
from core.update.report.report_texts import ReportTexts
from core.update.report.update_verdict import UpdateVerdict
from core.update.update_service import UpdateService


class CommandLine:
    """
    Runs DIU's commands without the user interface, for scripts and release tools.
    """

    CREATE_COMMAND: str = "create-update"
    """Command that creates an update package."""

    APPLY_COMMAND: str = "apply-update"
    """Command that applies an update package to a reskin."""

    EXIT_CLEAN: int = 0
    """Exit code: everything worked and nothing is left to do."""

    EXIT_CHECK: int = 1
    """Exit code: the reskin was updated, but parts of it need a look."""

    EXIT_ERRORS: int = 2
    """Exit code: something failed; no reskin was written."""

    AUTO_PACKAGE: str = "auto"
    """Stands for the package found in the folder next to DIU."""

    VERSION_SEPARATOR: str = "@"
    """Separates a path from its version, as in `OpenRaceMenu.zip@0.9.6`."""

    log: logging.Logger = logging.getLogger("CommandLine")

    __tool_version: str

    def __init__(self, tool_version: str) -> None:
        """
        Args:
            tool_version (str): Version of DIU.
        """

        self.__tool_version = tool_version

    @staticmethod
    def add_commands(parser: ArgumentParser) -> None:
        """
        Adds DIU's commands to a parser.

        Args:
            parser (ArgumentParser): The parser of DIU's arguments.
        """

        commands: _SubParsersAction[ArgumentParser] = parser.add_subparsers(
            dest="command", metavar="COMMAND"
        )

        create: ArgumentParser = commands.add_parser(
            CommandLine.CREATE_COMMAND,
            help="Creates an update package from old versions of a mod and its new "
            "version.",
        )
        create.add_argument(
            "--old",
            action="append",
            required=True,
            metavar="PATH[@VERSION]",
            help="An old version: SWF file, mod folder or archive (zip, 7z, rar); "
            "repeat for more versions. The version is read from the name unless given.",
        )
        create.add_argument(
            "--new", required=True, metavar="PATH[@VERSION]", help="The new version."
        )
        create.add_argument(
            "-o",
            "--output",
            required=True,
            help="Package to write: a .zip file or a folder.",
        )
        create.add_argument("--name", help="Name of the mod (default: from --new).")
        create.add_argument(
            "--exclude",
            action="append",
            default=[],
            metavar="SWF",
            help="Data path of an SWF (e.g. interface/map.swf) left out of the update: "
            "reskins keep their version. Repeat for more files.",
        )
        create.add_argument(
            "--replace",
            action="append",
            default=[],
            metavar="SWF",
            help="Data path of an SWF whose new version replaces reskins' versions, "
            "which are restyled again. Repeat for more files.",
        )

        apply: ArgumentParser = commands.add_parser(
            CommandLine.APPLY_COMMAND, help="Updates a reskin with an update package."
        )
        apply.add_argument(
            "package",
            help="The update package (.zip or folder), or 'auto' to find it in the "
            "folder 'packages' next to DIU.",
        )
        apply.add_argument(
            "reskin", help="The reskin: SWF file, mod folder or archive (zip, 7z, rar)."
        )
        apply.add_argument(
            "-o", "--output", required=True, help="Folder for the updated reskin."
        )
        apply.add_argument(
            "--conflicts",
            choices=[choice.value for choice in ConflictChoice],
            help="Side that wins all conflicts (default: the reskin for its look, the "
            "update for everything scripts rely on).",
        )
        apply.add_argument(
            "--choose",
            action="append",
            default=[],
            metavar="CONFLICT_ID=update|reskin",
            help="Decides a single conflict, by its id from the report.",
        )

    def run(self, arguments: Namespace, shutdown: bool = True) -> int:
        """
        Runs the command given in the arguments.

        Args:
            arguments (Namespace): The parsed arguments.
            shutdown (bool, optional):
                Whether to shut the virtual machine down afterwards, which ends its use
                in this process. Defaults to True.

        Returns:
            int: The exit code.
        """

        if not JavaRuntime.has_instance():
            JavaRuntime(get_current_path() / "res")

        try:
            if arguments.command == CommandLine.CREATE_COMMAND:
                return self.__create(arguments)

            return self.__apply(arguments)
        # Isolation boundary: every failure ends the command with the error exit code.
        except Exception as error:
            self.log.error(f"{error}", exc_info=True)
            return CommandLine.EXIT_ERRORS
        finally:
            if shutdown:
                JavaRuntime.get().shutdown()

    def __create(self, arguments: Namespace) -> int:
        """
        Creates an update package.

        Args:
            arguments (Namespace): The parsed arguments.

        Returns:
            int: The exit code.
        """

        UpdateService(self.__tool_version).create_update(
            [CommandLine.parse_input(value) for value in arguments.old],
            CommandLine.parse_input(arguments.new),
            Path(arguments.output),
            arguments.name,
            {
                **{path: FileHandling.Exclude for path in arguments.exclude},
                **{path: FileHandling.Replace for path in arguments.replace},
            },
        )
        self.log.info(f"Update package written to '{arguments.output}'.")

        return CommandLine.EXIT_CLEAN

    def __apply(self, arguments: Namespace) -> int:
        """
        Applies an update package to a reskin.

        Args:
            arguments (Namespace): The parsed arguments.

        Raises:
            ValueError: When a conflict choice is malformed.

        Returns:
            int: The exit code.
        """

        choices: dict[str, ConflictChoice] = {}
        for value in arguments.choose:
            conflict_id, separator, choice = str(value).rpartition("=")
            if not separator:
                raise ValueError(f"'{value}' is no CONFLICT_ID=update|reskin.")
            choices[conflict_id] = ConflictChoice(choice)

        result, report, report_path = UpdateService(self.__tool_version).apply_update(
            (
                None
                if arguments.package == CommandLine.AUTO_PACKAGE
                else Path(arguments.package)
            ),
            Path(arguments.reskin),
            Path(arguments.output),
            MergePolicy(
                default=(
                    None
                    if arguments.conflicts is None
                    else ConflictChoice(arguments.conflicts)
                ),
                choices=choices,
            ),
        )
        self.log.info(ReportTexts.describe_verdict(report))
        for check in ReportTexts.list_checks(report):
            self.log.info(f"- {check}")
        if result.outputs:
            self.log.info(f"Updated reskin written to '{arguments.output}'.")
        self.log.info(f"Report: '{report_path}'.")

        match ReportTexts.get_verdict(report):
            case UpdateVerdict.Clean:
                return CommandLine.EXIT_CLEAN
            case UpdateVerdict.Check:
                return CommandLine.EXIT_CHECK
            case UpdateVerdict.Failed:
                return CommandLine.EXIT_ERRORS

    @staticmethod
    def parse_input(value: str) -> tuple[Path, Optional[str]]:
        """
        Splits an input into its path and its version.

        Args:
            value (str): A path, optionally followed by `@` and a version.

        Returns:
            tuple[Path, Optional[str]]: The path and the version, if given.
        """

        path, separator, version = value.rpartition(CommandLine.VERSION_SEPARATOR)
        if separator and path and "/" not in version and "\\" not in version:
            return Path(path), version or None

        return Path(value), None
