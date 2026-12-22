"""
Copyright (c) Modding Forge
"""

from typing import Optional

from core.update.merge.merge_outcome import MergeOutcome
from core.update.model.file_update_status import FileUpdateStatus

from .file_report import FileReport
from .update_report import UpdateReport
from .update_verdict import UpdateVerdict


class ReportTexts:
    """
    Texts shared by the Markdown and the HTML report.
    """

    OUTCOMES: dict[MergeOutcome, str] = {
        MergeOutcome.Applied: "applied",
        MergeOutcome.Merged: "merged with the reskin's changes",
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
        "reskin wins for its look and the update for everything the mod's scripts rely "
        "on; single conflicts can be decided by their id."
    )
    """Explanation of the conflicts section."""

    RESTYLE_HINT: str = (
        "The update added these parts with the look of the new version; they may need "
        "restyling to match the reskin."
    )
    """Explanation of the restyle section."""

    KEPT_HINT: str = (
        "The reskin removed or renamed these parts, but the scripts of the new version "
        "may need them, so they are there again."
    )
    """Explanation of the section with parts restored for the new version."""

    UNMATCHED_HINT: str = (
        "The reskin has no counterpart for these parts of the old version (removed or "
        "rebuilt by the reskinner)."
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
                text += f" ({file.base_score:.0%} match)"

        return text + "."

    @staticmethod
    def get_verdict(report: UpdateReport) -> UpdateVerdict:
        """
        Args:
            report (UpdateReport): A report.

        Returns:
            UpdateVerdict: The overall result.
        """

        if report.has_failed:
            return UpdateVerdict.Failed

        return (
            UpdateVerdict.Check
            if ReportTexts.list_checks(report)
            else UpdateVerdict.Clean
        )

    @staticmethod
    def describe_verdict(report: UpdateReport) -> str:
        """
        Args:
            report (UpdateReport): A report.

        Returns:
            str: Sentence with the overall result for the user.
        """

        match ReportTexts.get_verdict(report):
            case UpdateVerdict.Failed:
                return "Nothing was changed: the reskin could not be updated safely."
            case UpdateVerdict.Check:
                return (
                    f"Updated to {report.mod_name} {report.target_version}. It should "
                    "work, but have a look at this:"
                )
            case UpdateVerdict.Clean:
                if report.is_up_to_date:
                    return (
                        f"Already up to date with {report.mod_name} "
                        f"{report.target_version}; nothing was changed."
                    )
                merged: int = sum(
                    script.outcome == MergeOutcome.Merged
                    for file in report.files
                    for script in file.scripts
                )
                return (
                    f"Done: updated to {report.mod_name} {report.target_version}. "
                    "Nothing left to do."
                    + (
                        f" Own changes in {merged} script(s) were taken over."
                        if merged
                        else ""
                    )
                )

    @staticmethod
    def list_checks(report: UpdateReport) -> list[str]:
        """
        Args:
            report (UpdateReport): A report.

        Returns:
            list[str]: What the user should look at, or why the update failed.
        """

        if report.has_failed:
            return [
                f"{file.path}: {file.error}"
                for file in report.files
                if file.status == FileUpdateStatus.Failed
            ] or [f"The reskin has no files of {report.mod_name} that change."]

        checks: list[str] = []
        for file in report.files:
            texts: list[str] = [
                f"{count} {text}"
                for count, text in (
                    (len(file.restyle), "new part(s) still have the original look"),
                    (len(file.kept), "removed part(s) are there again"),
                    (len(file.lost_changes), "own change(s) gave way to the update"),
                    (
                        len(file.failures) + len(file.unverified),
                        "own change(s) could not be taken over",
                    ),
                )
                if count
            ]
            if file.uncertain_base:
                texts.append("the old version is uncertain")
            if file.status in (
                FileUpdateStatus.NewInUpdate,
                FileUpdateStatus.ForcedReplaced,
            ):
                texts.append(ReportTexts.STATUSES[file.status].lower())
            if texts:
                checks.append(f"{file.path}: {', '.join(texts)}")

        return checks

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
