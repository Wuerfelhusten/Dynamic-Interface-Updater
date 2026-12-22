"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from core.update.change_formatter import ChangeFormatter
from core.update.element.element_change import ElementChange
from core.update.merge.merge_decision import MergeDecision
from core.update.merge.merge_outcome import MergeOutcome
from core.update.model.file_update_status import FileUpdateStatus
from core.update.writer.write_failure import WriteFailure

from .restyle_item import RestyleItem
from .script_report import ScriptReport


class FileReport(BaseModel, frozen=True):
    """
    Report section of a file of the reskin.
    """

    path: str
    """Path of the file relative to the mod's data folder."""

    status: FileUpdateStatus
    """What happened to the file."""

    base_version: Optional[str] = None
    """Old version the reskin was recognized as based on."""

    base_score: Optional[float] = None
    """Share of the old version's characters found unchanged in the reskin."""

    uncertain_base: bool = False
    """Whether the reskin matches its old version so little that the base is uncertain."""

    conflicts: list[MergeDecision] = []
    """Fields update and reskin changed differently, with the decision taken."""

    decided_scripts: list[MergeDecision] = []
    """Scripts both changed differently whose conflicts the user decided."""

    restyle: list[RestyleItem] = []
    """Visible parts added with the update's look."""

    applied: list[ElementChange] = []
    """
    Applied changes besides scripts, one per element with the fields written (values:
    old version → new version).
    """

    already_present: int = 0
    """Number of the update's changes the reskin already had."""

    scripts: list[ScriptReport] = []
    """Scripts the update changed."""

    failures: list[WriteFailure] = []
    """Changes that could not be written."""

    kept: list[WriteFailure] = []
    """Changes not written on purpose, like removed parts the reskin still uses."""

    unverified: list[MergeDecision] = []
    """Written changes the check of the written file did not find."""

    unmatched_base: list[str] = []
    """Parts of the old version the reskin has no counterpart for."""

    reskin_changes: int = 0
    """Number of the reskin's own changes kept untouched."""

    error: Optional[str] = None
    """Error that stopped the update of the file."""

    @property
    def lost_changes(self) -> list[MergeDecision]:
        """Conflicts in which a change of the reskin gave way to the update."""

        return [d for d in self.conflicts if d.outcome == MergeOutcome.ConflictUpdate]

    @property
    def applied_count(self) -> int:
        """Number of applied changes, with runs of equal changes over frames as one."""

        return len(ChangeFormatter.group_frames(self.applied))

    @property
    def written_count(self) -> int:
        """Number of applied changes and written scripts."""

        return self.applied_count + sum(1 for script in self.scripts if script.written)
