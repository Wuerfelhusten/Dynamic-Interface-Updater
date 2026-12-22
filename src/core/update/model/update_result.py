"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel

from .file_update_result import FileUpdateResult
from .file_update_status import FileUpdateStatus


class UpdateResult(BaseModel, frozen=True):
    """
    Result of updating a reskin.
    """

    files: list[FileUpdateResult]
    """Results of the reskin's files."""

    outputs: dict[str, bytes]
    """Paths of the files that changed mapped to their new contents."""

    @property
    def has_failed(self) -> bool:
        """
        Whether the reskin could not be updated: a file failed, or the package updates
        none of its files. There are no outputs then.
        """

        return any(file.status == FileUpdateStatus.Failed for file in self.files) or all(
            file.status == FileUpdateStatus.NotInUpdate for file in self.files
        )
