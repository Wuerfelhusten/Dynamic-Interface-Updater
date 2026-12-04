"""
Copyright (c) Modding Forge
"""

from typing import Optional

from core.update.merge.merge_outcome import MergeOutcome
from core.update.model.file_update_status import FileUpdateStatus

from .file_report import FileReport


class ReportTexts:
    """
    Texts shared by the Markdown and the HTML report.
    """

    OUTCOMES: dict[MergeOutcome, str] = {
        MergeOutcome.Applied: "applied",
        MergeOutcome.AlreadyPresent: "already present",
        MergeOutcome.ConflictUpdate: "update applied",
        MergeOutcome.ConflictReskin: "reskin kept",
    }
    """Texts of the merge outcomes."""

    STATUSES: dict[FileUpdateStatus, str] = {
        FileUpdateStatus.Updated: "Updated",
        FileUpdateStatus.Replaced: "Replaced by the new version (it was unchanged)",
        FileUpdateStatus.AlreadyUpdated: "Already up to date",
        FileUpdateStatus.NotInUpdate: "Not part of the update, kept",
        FileUpdateStatus.NewInUpdate: (
            "Kept: the new version adds its own version of this file, which the "
            "reskin's file overrides"
        ),
        FileUpdateStatus.RemovedInUpdate: "Removed in the new version, kept",
        FileUpdateStatus.Excluded: (
            "Excluded from the update by its creator, the reskin's file is kept unchanged"
        ),
        FileUpdateStatus.ForcedReplaced: (
            "Replaced by the new version as the update's creator demands; restyle it"
        ),
        FileUpdateStatus.Failed: "Failed",
    }
    """Texts of the file results."""

    CONFLICT_HINT: str = (
        "Both the update and the reskin changed these. Unless decided otherwise, the "
        "update was applied; single conflicts can be decided by their id."
    )
    """Explanation of the conflicts section."""

    RESTYLE_HINT: str = (
        "The update added these parts with the look of the new version; they may need "
        "restyling to match the reskin."
    )
    """Explanation of the restyle section."""

    KEPT_HINT: str = (
        "The update removes these parts, but the reskin still uses them, so they were "
        "kept."
    )
    """Explanation of the section with parts kept for the reskin."""

    UNMATCHED_HINT: str = (
        "The reskin has no counterpart for these parts of the old version (removed or "
        "rebuilt by the reskinner); changes of the update to them could not be applied."
    )
    """Explanation of the section with unmatched parts."""

    @staticmethod
    def describe_result(file: FileReport) -> str:
        """
        Args:
            file (FileReport): A file's section.

        Returns:
            str: Sentence describing what happened to the file.
        """

        text: str = ReportTexts.STATUSES[file.status]
        if file.base_version is not None:
            text += f"; based on version {file.base_version}"
            if file.base_score is not None:
                text += f" ({file.base_score:.0%} of its parts unchanged in the reskin)"

        return text + "."

    @staticmethod
    def describe_base_warning(file: FileReport) -> Optional[str]:
        """
        Args:
            file (FileReport): A file's section.

        Returns:
            Optional[str]: Warning about an uncertain base version, if any.
        """

        if not file.uncertain_base:
            return None

        return (
            "The reskin matches this old version only weakly; it may be based on "
            "another version or rebuilt. Check the result carefully."
        )

    @staticmethod
    def count_problems(file: FileReport) -> int:
        """
        Args:
            file (FileReport): A file's section.

        Returns:
            int: Number of changes not written or not verified, and errors.
        """

        return len(file.failures) + len(file.unverified) + (1 if file.error else 0)
