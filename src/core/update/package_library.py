"""
Copyright (c) Modding Forge
"""

import logging
from pathlib import Path
from typing import Iterable, Optional

from core.mod.version_detector import VersionDetector

from .model.update_package import UpdatePackage
from .update_package_file import UpdatePackageFile


class PackageLibrary:
    """
    Folder with update packages, to find the package for a reskin by its files.
    """

    FOLDER_NAME: str = "packages"
    """Name of the folder next to DIU."""

    log: logging.Logger = logging.getLogger("PackageLibrary")

    __folder: Path

    def __init__(self, folder: Path) -> None:
        """
        Args:
            folder (Path): Folder with the packages; does not have to exist.
        """

        self.__folder = folder

    def find(self, reskin_paths: Iterable[str]) -> Path:
        """
        Finds the package that updates the most files of a reskin; of several versions
        of a mod, the one to the latest version.

        Args:
            reskin_paths (Iterable[str]): Data paths of the reskin's SWF files.

        Raises:
            FileNotFoundError: When no package updates any of the files.

        Returns:
            Path: The package.
        """

        paths: set[str] = {path.lower() for path in reskin_paths}
        best: Optional[Path] = None
        best_rank: tuple[int, tuple[object, ...]] = (0, ())
        for path in self.__list_packages():
            try:
                package: UpdatePackage = UpdatePackageFile.load_manifest(path)
            # Isolation boundary: a broken package must not hide the others.
            except Exception as error:
                self.log.warning(f"Skipped '{path}': {error}")
                continue

            count: int = len(paths & PackageLibrary.__get_paths(package))
            rank: tuple[int, tuple[object, ...]] = (
                count,
                VersionDetector.get_sort_key(package.target_version),
            )
            if count and rank > best_rank:
                best, best_rank = path, rank

        if best is None:
            raise FileNotFoundError(
                f"No update package for this reskin in '{self.__folder}'."
            )

        self.log.info(f"Found the update package '{best}'.")

        return best

    def __list_packages(self) -> list[Path]:
        """
        Returns:
            list[Path]: Zip files and folders in the library.
        """

        if not self.__folder.is_dir():
            return []

        return sorted(
            path
            for path in self.__folder.iterdir()
            if path.is_dir() or path.suffix.lower() == UpdatePackageFile.ZIP_SUFFIX
        )

    @staticmethod
    def __get_paths(package: UpdatePackage) -> set[str]:
        """
        Args:
            package (UpdatePackage): A package.

        Returns:
            set[str]: Lower case data paths of its files, in the old and new versions.
        """

        paths: set[str] = set()
        for file in package.files:
            paths.add(file.path.lower())
            paths.update(
                source.path.lower() for source in file.sources if source.path is not None
            )

        return paths
