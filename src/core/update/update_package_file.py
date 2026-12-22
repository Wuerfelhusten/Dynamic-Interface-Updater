"""
Copyright (c) Modding Forge
"""

import logging
import zipfile
from pathlib import Path
from typing import Optional

from .model.update_bundle import UpdateBundle
from .model.update_package import UpdatePackage


class UpdatePackageFile:
    """
    Saves and loads update packages, as folder or as zip file.
    """

    ZIP_SUFFIX: str = ".zip"
    """Suffix of packages saved as zip file."""

    log: logging.Logger = logging.getLogger("UpdatePackageFile")

    @staticmethod
    def save(bundle: UpdateBundle, path: Path) -> None:
        """
        Saves a package: as zip file if the path ends with `.zip`, otherwise as folder.

        Args:
            bundle (UpdateBundle): The package.
            path (Path): Path of the zip file or the folder.
        """

        manifest: bytes = bundle.package.model_dump_json(
            indent=4, by_alias=True, exclude_defaults=True
        ).encode("utf-8")
        files: dict[str, bytes] = {UpdatePackage.MANIFEST_NAME: manifest}
        files.update(bundle.contents)

        UpdatePackageFile.log.info(f"Saving update package to '{path}'...")
        if path.suffix.lower() == UpdatePackageFile.ZIP_SUFFIX:
            path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, content in files.items():
                    archive.writestr(name, content)
        else:
            for name, content in files.items():
                file_path: Path = path / name
                file_path.parent.mkdir(parents=True, exist_ok=True)
                file_path.write_bytes(content)

    @staticmethod
    def load(path: Path) -> UpdateBundle:
        """
        Loads a package from a zip file or a folder.

        Args:
            path (Path): Path of the zip file or the folder.

        Raises:
            FileNotFoundError: When the package has no manifest.
            ValueError: When the package needs a newer version of DIU.

        Returns:
            UpdateBundle: The package.
        """

        files: dict[str, bytes] = {}
        if path.is_file():
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if not name.endswith("/"):
                        files[name] = archive.read(name)
        else:
            for file_path in path.rglob("*"):
                if file_path.is_file():
                    files[file_path.relative_to(path).as_posix()] = (
                        file_path.read_bytes()
                    )

        manifest: Optional[bytes] = files.pop(UpdatePackage.MANIFEST_NAME, None)
        if manifest is None:
            raise FileNotFoundError(
                f"'{path}' contains no {UpdatePackage.MANIFEST_NAME}."
            )

        return UpdateBundle(
            package=UpdatePackageFile.__parse_manifest(manifest, path), contents=files
        )

    @staticmethod
    def load_manifest(path: Path) -> UpdatePackage:
        """
        Loads only the manifest of a package, which is much faster than all of it.

        Args:
            path (Path): Path of the zip file or the folder.

        Raises:
            FileNotFoundError: When the package has no manifest.
            ValueError: When the package needs a newer version of DIU.

        Returns:
            UpdatePackage: The manifest.
        """

        if not UpdatePackageFile.is_package(path):
            raise FileNotFoundError(
                f"'{path}' contains no {UpdatePackage.MANIFEST_NAME}."
            )

        manifest: bytes
        if path.is_file():
            with zipfile.ZipFile(path) as archive:
                manifest = archive.read(UpdatePackage.MANIFEST_NAME)
        else:
            manifest = (path / UpdatePackage.MANIFEST_NAME).read_bytes()

        return UpdatePackageFile.__parse_manifest(manifest, path)

    @staticmethod
    def is_package(path: Path) -> bool:
        """
        Args:
            path (Path): Path of a file or folder.

        Returns:
            bool: Whether it is an update package.
        """

        if path.is_dir():
            return (path / UpdatePackage.MANIFEST_NAME).is_file()

        if not zipfile.is_zipfile(path):
            return False

        with zipfile.ZipFile(path) as archive:
            return UpdatePackage.MANIFEST_NAME in archive.namelist()

    @staticmethod
    def __parse_manifest(manifest: bytes, path: Path) -> UpdatePackage:
        """
        Args:
            manifest (bytes): Content of a manifest.
            path (Path): Path of its package, for the error.

        Raises:
            ValueError: When the package needs a newer version of DIU.

        Returns:
            UpdatePackage: The manifest.
        """

        package: UpdatePackage = UpdatePackage.model_validate_json(manifest)
        if package.format_version > UpdatePackage.FORMAT_VERSION:
            raise ValueError(
                f"'{path}' was created with DIU {package.tool_version} and needs a newer "
                "version of DIU."
            )

        return package
