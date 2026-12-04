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

        package: UpdatePackage = UpdatePackage.model_validate_json(manifest)
        if package.format_version > UpdatePackage.FORMAT_VERSION:
            raise ValueError(
                f"'{path}' was created with DIU {package.tool_version} and needs a newer "
                "version of DIU."
            )

        return UpdateBundle(package=package, contents=files)
