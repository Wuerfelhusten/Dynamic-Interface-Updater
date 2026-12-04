"""
Copyright (c) Modding Forge
"""

import logging
import shutil
from pathlib import Path
from typing import Optional

from core.update.model.file_update_result import FileUpdateResult
from core.update.model.update_result import UpdateResult

from .mod_contents import ModContents


class ModOutputWriter:
    """
    Writes an updated reskin as a mod folder, ready for mod managers: the reskin's files
    with the updated SWF files as loose files, which win over files in BSAs.
    """

    log: logging.Logger = logging.getLogger("ModOutputWriter")

    @staticmethod
    def write(reskin: ModContents, result: UpdateResult, output: Path) -> None:
        """
        Writes the updated reskin into a folder.

        Args:
            reskin (ModContents): The reskin that was updated.
            result (UpdateResult): The result of updating it.
            output (Path): Folder to write the mod into; must not be the reskin's.

        Raises:
            ValueError: When the output folder is the reskin's folder.
        """

        if reskin.folder is not None and output.resolve() == reskin.folder.resolve():
            raise ValueError("The output folder must not be the reskin's folder.")

        ModOutputWriter.log.info(f"Writing the updated reskin to '{output}'...")
        output.mkdir(parents=True, exist_ok=True)
        if reskin.folder is not None:
            shutil.copytree(reskin.folder, output, dirs_exist_ok=True)

        for file_result in result.files:
            new_path: str = file_result.output_path or file_result.path
            data: Optional[bytes] = result.outputs.get(new_path)
            if data is None:
                continue

            target: Path = output / ModOutputWriter.__get_relative_path(
                reskin, file_result, new_path
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

            moved: bool = new_path != file_result.path
            location: Optional[ModContents.Location] = reskin.locations.get(
                file_result.path
            )
            if moved and location is not None and location.bsa is None:
                (output / location.relative_path).unlink(missing_ok=True)

    @staticmethod
    def __get_relative_path(
        reskin: ModContents, file_result: FileUpdateResult, new_path: str
    ) -> str:
        """
        Gets where an updated file belongs in the mod folder: at its old loose file,
        moved like the update moved it, or at its data path.

        Args:
            reskin (ModContents): The reskin.
            file_result (FileUpdateResult): Result of the file.
            new_path (str): Data path of the file in the new version.

        Returns:
            str: Path relative to the mod folder.
        """

        location: Optional[ModContents.Location] = reskin.locations.get(file_result.path)
        if location is None or location.bsa is not None or reskin.folder is None:
            return new_path

        relative: str = location.relative_path
        # Keep folders before the data path, like an installer's option folder.
        prefix: str = relative[: len(relative) - len(file_result.path)]

        return (
            prefix + new_path
            if relative.lower().endswith(file_result.path)
            else new_path
        )
