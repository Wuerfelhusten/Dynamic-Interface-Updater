"""
Copyright (c) Modding Forge
"""

from pathlib import Path
from typing import Optional

from pydantic import BaseModel


class ModContents:
    """
    SWF files of a mod read from a file, a folder or an archive, with where they were
    found.
    """

    class Location(BaseModel, frozen=True):
        """
        Where an SWF file of a mod was found.
        """

        relative_path: str
        """Path of the file (or its archive) relative to the mod's folder, with `/`."""

        bsa: Optional[str] = None
        """Path of the BSA that contains the file, relative to the mod's folder."""

    name: str
    """Name of the mod's file or folder, without suffix."""

    version: Optional[str]
    """Version of the mod, detected from its name or given."""

    source: Path
    """The file, folder or archive the mod was read from."""

    folder: Optional[Path]
    """Folder with the mod's files (extracted for archives); None for single SWFs."""

    files: dict[str, bytes]
    """
    Paths of the SWF files relative to the data folder (with `/`, lower case, for
    example `interface/racesex_menu.swf`) mapped to their contents.
    """

    locations: dict[str, "ModContents.Location"]
    """Paths of the SWF files mapped to where they were found."""

    def __init__(
        self,
        name: str,
        version: Optional[str],
        source: Path,
        folder: Optional[Path],
        files: dict[str, bytes],
        locations: dict[str, "ModContents.Location"],
    ) -> None:
        """
        Args:
            name (str): Name of the mod's file or folder, without suffix.
            version (Optional[str]): Version of the mod, if known.
            source (Path): The file, folder or archive the mod was read from.
            folder (Optional[Path]): Folder with the mod's files, if any.
            files (dict[str, bytes]): Paths of the SWF files mapped to their contents.
            locations (dict[str, ModContents.Location]):
                Paths of the SWF files mapped to where they were found.
        """

        self.name = name
        self.version = version
        self.source = source
        self.folder = folder
        self.files = files
        self.locations = locations
