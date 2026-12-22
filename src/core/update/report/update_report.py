"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel

from core.update.model.file_update_status import FileUpdateStatus

from .file_report import FileReport


class UpdateReport(BaseModel, frozen=True):
    """
    Report of updating a reskin, for the person applying the update.
    """

    mod_name: str
    """Name of the updated mod."""

    target_version: str
    """New version of the mod."""

    source_versions: list[str]
    """Old versions the package updates from."""

    tool_version: str
    """Version of the tool that applied the update."""

    has_failed: bool
    """Whether the reskin could not be updated and nothing was written."""

    files: list[FileReport]
    """Sections of the reskin's files."""

    @property
    def is_up_to_date(self) -> bool:
        """Whether the update changes none of the reskin's files."""

        return not any(
            file.status
            in (
                FileUpdateStatus.Updated,
                FileUpdateStatus.Replaced,
                FileUpdateStatus.ForcedReplaced,
                FileUpdateStatus.Failed,
            )
            for file in self.files
        )

    @property
    def conflict_count(self) -> int:
        """Number of conflicts in all files."""

        return sum(len(file.conflicts) for file in self.files)

    @property
    def problem_count(self) -> int:
        """Number of failed files, changes not written and changes not verified."""

        return sum(
            len(file.failures) + len(file.unverified) + (1 if file.error else 0)
            for file in self.files
        )
