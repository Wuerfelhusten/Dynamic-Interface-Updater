"""
Copyright (c) Modding Forge
"""

import logging
from pathlib import Path, PurePosixPath
from typing import Optional

from cutleast_core_lib.core.utilities.exe_info import get_current_path

from core.mod.mod_contents import ModContents
from core.mod.mod_loader import ModLoader
from core.mod.mod_output_writer import ModOutputWriter
from core.mod.version_detector import VersionDetector

from .merge.merge_policy import MergePolicy
from .model.file_handling import FileHandling
from .model.mod_version import ModVersion
from .model.update_bundle import UpdateBundle
from .model.update_result import UpdateResult
from .report.html_report_writer import HtmlReportWriter
from .report.markdown_report_writer import MarkdownReportWriter
from .report.update_report import UpdateReport
from .report.update_report_builder import UpdateReportBuilder
from .reskin_updater import ReskinUpdater
from .update_creator import UpdateCreator
from .package_library import PackageLibrary
from .update_package_file import UpdatePackageFile


class UpdateService:
    """
    Creates and applies updates from and to mods on disk, for the command line and the
    user interface alike.
    """

    REPORT_SUFFIX: str = " (DIU report)"
    """Suffix of the report files, written next to the output folder."""

    log: logging.Logger = logging.getLogger("UpdateService")

    __tool_version: str
    __library: PackageLibrary

    def __init__(
        self, tool_version: str, library: Optional[PackageLibrary] = None
    ) -> None:
        """
        Args:
            tool_version (str): Version of DIU, written into packages and reports.
            library (Optional[PackageLibrary], optional):
                Finds packages for reskins. Defaults to None, the folder next to DIU.
        """

        self.__tool_version = tool_version
        self.__library = library or PackageLibrary(
            get_current_path() / PackageLibrary.FOLDER_NAME
        )

    def create_update(
        self,
        old_inputs: list[tuple[Path, Optional[str]]],
        new_input: tuple[Path, Optional[str]],
        output: Path,
        mod_name: Optional[str] = None,
        handlings: Optional[dict[str, FileHandling]] = None,
    ) -> UpdateBundle:
        """
        Creates an update package from mods on disk and saves it.

        Args:
            old_inputs (list[tuple[Path, Optional[str]]]):
                Old versions: SWF files, mod folders or mod archives, each with its
                version (None to detect it from the name).
            new_input (tuple[Path, Optional[str]]): The new version, likewise.
            output (Path): Package to write: a `.zip` file or a folder.
            mod_name (Optional[str], optional):
                Name of the mod; read from the new version's name if None. Defaults to
                None.
            handlings (Optional[dict[str, FileHandling]], optional):
                Data paths of files of the new version mapped to how reskins' versions
                are handled; other files are merged. Defaults to None.

        Raises:
            ValueError:
                When a version can not be detected, versions repeat, or a handled file
                is no file of the new version.

        Returns:
            UpdateBundle: The package.
        """

        loader = ModLoader()
        try:
            old_mods: list[ModContents] = [
                loader.load(path, version) for path, version in old_inputs
            ]
            new_mod: ModContents = loader.load(*new_input)
        finally:
            loader.clean()

        versions: list[str] = [
            UpdateService.__require_version(mod) for mod in [*old_mods, new_mod]
        ]
        if len(set(versions)) != len(versions):
            raise ValueError(f"Every version must be given once: {versions}.")

        bundle: UpdateBundle = UpdateCreator(self.__tool_version).create(
            mod_name or VersionDetector.get_mod_name(new_mod.name),
            [
                ModVersion(version=version, files=mod.files)
                for version, mod in zip(versions, old_mods)
            ],
            ModVersion(version=versions[-1], files=new_mod.files),
            {
                ModLoader.normalize(PurePosixPath(path.replace("\\", "/"))): handling
                for path, handling in (handlings or {}).items()
            },
        )
        UpdatePackageFile.save(bundle, output)

        return bundle

    def apply_update(
        self,
        package: Optional[Path],
        reskin: Path,
        output: Path,
        policy: Optional[MergePolicy] = None,
    ) -> tuple[UpdateResult, UpdateReport, Path]:
        """
        Applies an update package to a reskin on disk and writes the updated reskin as
        mod folder, with the report next to it. If the reskin can not be updated safely
        or is up to date, only the report is written.

        Args:
            package (Optional[Path]):
                The package: a `.zip` file or a folder; None to find it in the folder with
                packages next to DIU.
            reskin (Path): The reskin: an SWF file, a mod folder or a mod archive.
            output (Path): Folder to write the updated reskin into.
            policy (Optional[MergePolicy], optional):
                Decides conflicts. Defaults to None, the side that owns the element wins.

        Raises:
            FileNotFoundError: When no package for the reskin is found.

        Returns:
            tuple[UpdateResult, UpdateReport, Path]:
                The result, the report and the path of the HTML report.
        """

        loader = ModLoader()
        try:
            reskin_mod: ModContents = loader.load(reskin)
            bundle: UpdateBundle = UpdatePackageFile.load(
                package or self.__library.find(reskin_mod.files)
            )
            result: UpdateResult = ReskinUpdater(bundle, policy or MergePolicy()).update(
                reskin_mod.files
            )
            if result.outputs:
                ModOutputWriter.write(reskin_mod, result, output)
        finally:
            loader.clean()

        report: UpdateReport = UpdateReportBuilder.build(
            bundle, result, self.__tool_version
        )
        report_path: Path = output.with_name(
            f"{output.name}{UpdateService.REPORT_SUFFIX}.html"
        )
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(HtmlReportWriter.render(report), "utf-8")
        report_path.with_suffix(".md").write_text(
            MarkdownReportWriter.render(report), "utf-8"
        )
        self.log.info(f"Report written to '{report_path}'.")

        return result, report, report_path

    @staticmethod
    def __require_version(mod: ModContents) -> str:
        """
        Args:
            mod (ModContents): A mod.

        Raises:
            ValueError: When the mod's version is unknown.

        Returns:
            str: The mod's version.
        """

        if mod.version is None:
            raise ValueError(
                f"The version of '{mod.source}' can not be read from its name; give it "
                "explicitly."
            )

        return mod.version
