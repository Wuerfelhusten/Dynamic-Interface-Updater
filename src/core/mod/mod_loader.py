"""
Copyright (c) Modding Forge
"""

import logging
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Optional

from cutleast_core_lib.core.filesystem.archive import Archive
from sse_bsa import BSAArchive

from .mod_contents import ModContents
from .version_detector import VersionDetector


class ModLoader:
    """
    Reads the SWF files of a mod from an SWF file, a mod folder (loose files and BSAs)
    or a mod archive (zip directly, 7z and rar through 7-zip). Paths are normalized to
    the data folder by their `interface` folder, so that folders around it (`Data`,
    installer options …) do not matter. Extracted archives are kept until `clean()`.
    """

    SWF_SUFFIX: str = ".swf"
    """Suffix of SWF files."""

    BSA_SUFFIX: str = ".bsa"
    """Suffix of Bethesda archives."""

    ARCHIVE_SUFFIXES: frozenset[str] = frozenset({".zip", ".7z", ".rar"})
    """Suffixes of mod archives."""

    INTERFACE_FOLDER: str = "interface"
    """Folder of the game's data folder that holds the UI files."""

    log: logging.Logger = logging.getLogger("ModLoader")

    __temp_folders: list[Path]

    def __init__(self) -> None:
        """
        Starts without extracted archives.
        """

        self.__temp_folders = []

    def load(self, path: Path, version: Optional[str] = None) -> ModContents:
        """
        Reads the SWF files of a mod.

        Args:
            path (Path): An SWF file, a mod folder or a mod archive.
            version (Optional[str], optional):
                Version of the mod; detected from the name if None. Defaults to None.

        Raises:
            FileNotFoundError: When the path does not exist.
            ValueError: When the path is no SWF file, folder or supported archive.

        Returns:
            ModContents: The mod's SWF files.
        """

        if not path.exists():
            raise FileNotFoundError(f"'{path}' does not exist.")

        name: str = path.stem if path.is_file() else path.name
        detected_version: Optional[str] = version or VersionDetector.detect(name)
        self.log.info(f"Reading '{path}' (version {detected_version or 'unknown'})...")

        if path.is_dir():
            return self.__load_folder(path, name, detected_version, path)

        suffix: str = path.suffix.lower()
        if suffix == ModLoader.SWF_SUFFIX:
            relative: str = ModLoader.normalize(PurePosixPath(path.as_posix()))
            return ModContents(
                name,
                detected_version,
                path,
                None,
                {relative: path.read_bytes()},
                {relative: ModContents.Location(relative_path=path.name)},
            )

        if suffix in ModLoader.ARCHIVE_SUFFIXES:
            return self.__load_folder(self.__extract(path), name, detected_version, path)

        raise ValueError(f"'{path}' is no SWF file, folder or mod archive.")

    def clean(self) -> None:
        """
        Removes the folders archives were extracted to.
        """

        for folder in self.__temp_folders:
            shutil.rmtree(folder, ignore_errors=True)

        self.__temp_folders = []

    @staticmethod
    def normalize(path: PurePosixPath) -> str:
        """
        Normalizes a path to the data folder: from its `interface` folder on, if it has
        one, and in lower case.

        Args:
            path (PurePosixPath): Path of a file in a mod or archive.

        Returns:
            str: The normalized path, for example `interface/racesex_menu.swf`.
        """

        parts: list[str] = [part.lower() for part in path.parts]
        if ModLoader.INTERFACE_FOLDER in parts:
            parts = parts[parts.index(ModLoader.INTERFACE_FOLDER) :]
        elif len(parts) > 1:
            parts = parts[-1:]

        return "/".join(parts)

    def __load_folder(
        self, folder: Path, name: str, version: Optional[str], source: Path
    ) -> ModContents:
        """
        Reads the loose SWF files and the SWF files in BSAs of a folder. Loose files win
        over files in BSAs, like in the game.

        Args:
            folder (Path): The folder.
            name (str): Name of the mod.
            version (Optional[str]): Version of the mod.
            source (Path): The folder or archive the mod was read from.

        Returns:
            ModContents: The mod's SWF files.
        """

        files: dict[str, bytes] = {}
        locations: dict[str, ModContents.Location] = {}

        for bsa_path in sorted(folder.rglob(f"*{ModLoader.BSA_SUFFIX}")):
            bsa_relative: str = bsa_path.relative_to(folder).as_posix()
            archive = BSAArchive(bsa_path)
            for file in archive.glob(f"**/*{ModLoader.SWF_SUFFIX}"):
                relative = ModLoader.normalize(PurePosixPath(file.replace("\\", "/")))
                files[relative] = archive.get_file_stream(Path(file)).read()
                locations[relative] = ModContents.Location(
                    relative_path=relative, bsa=bsa_relative
                )

        for swf_path in sorted(folder.rglob("*")):
            if not swf_path.is_file() or swf_path.suffix.lower() != ModLoader.SWF_SUFFIX:
                continue

            relative_path: str = swf_path.relative_to(folder).as_posix()
            relative = ModLoader.normalize(PurePosixPath(relative_path))
            if relative in locations and locations[relative].bsa is None:
                self.log.warning(
                    f"'{relative}' exists more than once; using "
                    f"'{locations[relative].relative_path}'."
                )
                continue

            files[relative] = swf_path.read_bytes()
            locations[relative] = ModContents.Location(relative_path=relative_path)

        self.log.info(f"Found {len(files)} SWF file(s).")

        return ModContents(name, version, source, folder, files, locations)

    def __extract(self, archive_path: Path) -> Path:
        """
        Extracts a mod archive into a temporary folder.

        Args:
            archive_path (Path): The archive.

        Returns:
            Path: The folder with the extracted files.
        """

        folder = Path(tempfile.mkdtemp(prefix="DIU_"))
        self.__temp_folders.append(folder)

        if archive_path.suffix.lower() == ".zip":
            with zipfile.ZipFile(archive_path) as archive:
                archive.extractall(folder)
        else:
            Archive(archive_path).extract_all(folder)

        return folder
