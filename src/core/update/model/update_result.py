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
    def has_conflicts(self) -> bool:
        """Whether the update and the reskin changed an element differently."""

        return any(
            decision.outcome.is_conflict
            for file in self.files
            for decision in file.decisions
        )

    @property
    def has_errors(self) -> bool:
        """Whether a file or a change could not be updated or verified."""

        return any(
            file.status == FileUpdateStatus.Failed
            or any(not failure.kept for failure in file.failures)
            or file.unverified
            for file in self.files
        )
