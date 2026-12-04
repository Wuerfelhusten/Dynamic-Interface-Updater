"""
Copyright (c) Modding Forge
"""

import difflib
import hashlib
import logging
import re
from typing import Optional

from core.swf.character_mapping import CharacterMapping
from core.swf.character_matcher import CharacterMatcher
from core.swf.match_mode import MatchMode
from core.swf.swf_document import SwfDocument
from core.update.element.element_differ import ElementDiffer
from core.update.element.element_kind import ElementKind
from core.update.element.swf_diff import SwfDiff

from .model.file_handling import FileHandling
from .model.mod_version import ModVersion
from .model.script_diff import ScriptDiff
from .model.update_bundle import UpdateBundle
from .model.update_file import UpdateFile
from .model.update_file_source import UpdateFileSource
from .model.update_package import UpdatePackage
from .summary_writer import SummaryWriter
from .script_extractor import ScriptExtractor


class UpdateCreator:
    """
    Creates update packages from old versions of a mod and its new version. Mod
    authors may build their files in any way; characters are matched without their
    ids.
    """

    FILES_FOLDER: str = "files"
    """Folder of the SWF files in a package."""

    SCRIPTS_FOLDER: str = "scripts"
    """Folder of the decompiled scripts in a package."""

    SCRIPT_KINDS: frozenset[ElementKind] = frozenset(
        {ElementKind.ClassScript, ElementKind.FrameScript}
    )
    """Kinds of elements that are scripts."""

    UNSAFE_NAME_PATTERN: re.Pattern[str] = re.compile(r"[^A-Za-z0-9._-]+")
    """Characters replaced in names of files in a package."""

    log: logging.Logger = logging.getLogger("UpdateCreator")

    __tool_version: str

    def __init__(self, tool_version: str) -> None:
        """
        Args:
            tool_version (str): Version of the tool, stored in the packages.
        """

        self.__tool_version = tool_version

    def create(
        self,
        mod_name: str,
        old_versions: list[ModVersion],
        new_version: ModVersion,
        handlings: Optional[dict[str, FileHandling]] = None,
    ) -> UpdateBundle:
        """
        Creates an update package.

        Args:
            mod_name (str): Name of the mod.
            old_versions (list[ModVersion]): Old versions reskins can be updated from.
            new_version (ModVersion): New version of the mod.
            handlings (Optional[dict[str, FileHandling]], optional):
                Paths of files of the new version mapped to how reskins' versions are
                handled; other files are merged. Defaults to None.

        Raises:
            ValueError: When a handled file is no file of the new version.

        Returns:
            UpdateBundle: The package in memory.
        """

        if handlings is None:
            handlings = {}
        unknown: list[str] = sorted(set(handlings) - set(new_version.files))
        if unknown:
            raise ValueError(
                f"No files of the new version: {', '.join(f"'{path}'" for path in unknown)}."
            )

        self.log.info(
            f"Creating update for '{mod_name}' from "
            f"{', '.join(repr(old.version) for old in old_versions)} to "
            f"'{new_version.version}'..."
        )

        contents: dict[str, bytes] = {}
        old_paths: set[str] = set()
        for old_version in old_versions:
            old_paths.update(old_version.files)
        new_paths: set[str] = set(new_version.files)
        moves: dict[str, str] = UpdateCreator.__find_moves(
            old_paths - new_paths, new_paths, old_versions
        )

        files: list[UpdateFile] = [
            self.__create_file(
                path, moves, old_versions, new_version, contents
            ).model_copy(update={"handling": handlings.get(path, FileHandling.Merge)})
            for path in sorted((old_paths | new_paths) - set(moves))
        ]
        package = UpdatePackage(
            format_version=UpdatePackage.FORMAT_VERSION,
            tool_version=self.__tool_version,
            mod_name=mod_name,
            target_version=new_version.version,
            source_versions=[old_version.version for old_version in old_versions],
            files=files,
        )
        contents[UpdatePackage.SUMMARY_NAME] = SummaryWriter.render(package).encode(
            "utf-8"
        )

        self.log.info(f"Update created with {len(files)} file(s).")

        return UpdateBundle(package=package, contents=contents)

    def __create_file(
        self,
        path: str,
        moves: dict[str, str],
        old_versions: list[ModVersion],
        new_version: ModVersion,
        contents: dict[str, bytes],
    ) -> UpdateFile:
        """
        Compares all old versions of a file with its new version.

        Args:
            path (str): Path of the file in the mod.
            moves (dict[str, str]): Old paths of moved files mapped to their new paths.
            old_versions (list[ModVersion]): Old versions of the mod.
            new_version (ModVersion): New version of the mod.
            contents (dict[str, bytes]): Contents of the package; extended in place.

        Returns:
            UpdateFile: The file's entry in the manifest.
        """

        target_data: Optional[bytes] = new_version.files.get(path)
        target_package_path: Optional[str] = None
        target_document: Optional[SwfDocument] = None
        if target_data is not None:
            target_package_path = UpdateCreator.__get_file_path(
                path, new_version.version
            )
            contents[target_package_path] = target_data
            target_document = SwfDocument.from_bytes(target_data)

        sources: list[UpdateFileSource] = []
        old_paths: list[str] = [path] + [
            old_path for old_path, new_path in moves.items() if new_path == path
        ]
        for old_version in old_versions:
            old_path: Optional[str] = next(
                (candidate for candidate in old_paths if candidate in old_version.files),
                None,
            )
            if old_path is None:
                continue

            source_data: bytes = old_version.files[old_path]
            sources.append(
                self.__create_source(
                    path,
                    None if old_path == path else old_path,
                    old_version.version,
                    source_data,
                    target_data,
                    target_package_path,
                    target_document,
                    contents,
                )
            )

        return UpdateFile(
            path=path,
            target_sha256=(
                None if target_data is None else hashlib.sha256(target_data).hexdigest()
            ),
            target_package_path=target_package_path,
            sources=sources,
        )

    def __create_source(
        self,
        path: str,
        old_path: Optional[str],
        version: str,
        source_data: bytes,
        target_data: Optional[bytes],
        target_package_path: Optional[str],
        target_document: Optional[SwfDocument],
        contents: dict[str, bytes],
    ) -> UpdateFileSource:
        """
        Compares an old version of a file with its new version.

        Args:
            path (str): Path of the file in the mod.
            old_path (Optional[str]): Path in the old version, if the file moved.
            version (str): Old version of the mod.
            source_data (bytes): Content of the old file.
            target_data (Optional[bytes]): Content of the new file, if any.
            target_package_path (Optional[str]): Path of the new file in the package.
            target_document (Optional[SwfDocument]): The loaded new file, if any.
            contents (dict[str, bytes]): Contents of the package; extended in place.

        Returns:
            UpdateFileSource: The old version's entry in the manifest.
        """

        sha256: str = hashlib.sha256(source_data).hexdigest()
        if source_data == target_data and target_package_path is not None:
            self.log.debug(f"'{path}' of version '{version}' is unchanged.")
            return UpdateFileSource(
                version=version,
                path=old_path,
                sha256=sha256,
                package_path=target_package_path,
                identical=True,
            )

        package_path: str = UpdateCreator.__get_file_path(path, version)
        contents[package_path] = source_data
        if target_document is None:
            return UpdateFileSource(
                version=version,
                path=old_path,
                sha256=sha256,
                package_path=package_path,
                identical=False,
            )

        self.log.info(f"Comparing '{path}' of version '{version}'...")
        source_document: SwfDocument = SwfDocument.from_bytes(source_data)
        mapping: CharacterMapping = CharacterMatcher(
            source_document, target_document, MatchMode.SeparateBuilds
        ).match()
        diff: SwfDiff = ElementDiffer(source_document, target_document, mapping).diff()

        return UpdateFileSource(
            version=version,
            path=old_path,
            sha256=sha256,
            package_path=package_path,
            identical=False,
            mapping=mapping,
            changes=diff.changes,
            scripts=UpdateCreator.__extract_scripts(
                path,
                version,
                diff,
                ScriptExtractor(source_document, target_document, mapping),
                contents,
            ),
        )

    @staticmethod
    def __find_moves(
        removed: set[str], new_paths: set[str], old_versions: list[ModVersion]
    ) -> dict[str, str]:
        """
        Finds files the new version moved: a path the new version lacks and a path of
        the new version with the same file name that no old version has together with
        it. Names must be unique among both.

        Args:
            removed (set[str]): Paths of old versions the new version lacks.
            new_paths (set[str]): Paths of the new version.
            old_versions (list[ModVersion]): The old versions.

        Returns:
            dict[str, str]: Old paths mapped to new paths.
        """

        moves: dict[str, str] = {}
        for old_path in sorted(removed):
            name: str = old_path.rsplit("/", 1)[-1]
            removed_names: list[str] = [
                path for path in removed if path.rsplit("/", 1)[-1] == name
            ]
            candidates: list[str] = [
                path
                for path in new_paths
                if path.rsplit("/", 1)[-1] == name
                and not any(
                    old_path in version.files and path in version.files
                    for version in old_versions
                )
            ]
            if len(removed_names) == 1 and len(candidates) == 1:
                moves[old_path] = candidates[0]

        if moves:
            UpdateCreator.log.info(f"Moved file(s): {moves}.")

        return moves

    @staticmethod
    def __extract_scripts(
        path: str,
        version: str,
        diff: SwfDiff,
        extractor: ScriptExtractor,
        contents: dict[str, bytes],
    ) -> list[ScriptDiff]:
        """
        Decompiles the changed scripts and stores them with their diffs.

        Args:
            path (str): Path of the file in the mod.
            version (str): Old version of the mod.
            diff (SwfDiff): Changes from the old to the new file.
            extractor (ScriptExtractor): Decompiler of both files.
            contents (dict[str, bytes]): Contents of the package; extended in place.

        Returns:
            list[ScriptDiff]: The stored scripts.
        """

        folder: str = "/".join(
            [UpdateCreator.SCRIPTS_FOLDER, path, UpdateCreator.__get_safe_name(version)]
        )
        scripts: list[ScriptDiff] = []
        used_names: set[str] = set()
        for change in diff.changes:
            if change.key.kind not in UpdateCreator.SCRIPT_KINDS:
                continue

            old_source, new_source = extractor.extract(change.key)
            name: str = UpdateCreator.__get_safe_name(change.label)
            while name in used_names:
                name += "_"
            used_names.add(name)

            old_path: Optional[str] = None
            if old_source is not None:
                old_path = f"{folder}/{name}.old.as"
                contents[old_path] = old_source.encode("utf-8")

            new_path: Optional[str] = None
            if new_source is not None:
                new_path = f"{folder}/{name}.new.as"
                contents[new_path] = new_source.encode("utf-8")

            diff_path: str = f"{folder}/{name}.diff"
            contents[diff_path] = "".join(
                difflib.unified_diff(
                    (old_source or "").splitlines(keepends=True),
                    (new_source or "").splitlines(keepends=True),
                    fromfile=f"{change.label} ({version})",
                    tofile=f"{change.label} (new)",
                )
            ).encode("utf-8")

            scripts.append(
                ScriptDiff(
                    key=change.key,
                    label=change.label,
                    old_path=old_path,
                    new_path=new_path,
                    diff_path=diff_path,
                )
            )

        return scripts

    @staticmethod
    def __get_file_path(path: str, version: str) -> str:
        """
        Args:
            path (str): Path of an SWF file in the mod.
            version (str): Version of the mod.

        Returns:
            str: Path of the file's version in the package.
        """

        return "/".join(
            [
                UpdateCreator.FILES_FOLDER,
                path,
                f"{UpdateCreator.__get_safe_name(version)}.swf",
            ]
        )

    @staticmethod
    def __get_safe_name(text: str) -> str:
        """
        Args:
            text (str): A name, for example a version or a label.

        Returns:
            str: The name with characters other than letters, digits, `.`, `_` and `-`
                replaced, usable as file name.
        """

        return UpdateCreator.UNSAFE_NAME_PATTERN.sub("_", text).strip("_") or "_"
