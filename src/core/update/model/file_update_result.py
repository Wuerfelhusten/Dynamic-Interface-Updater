"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from core.update.merge.merge_decision import MergeDecision
from core.update.writer.write_failure import WriteFailure

from .file_update_status import FileUpdateStatus


class FileUpdateResult(BaseModel, frozen=True):
    """
    Result of updating a file of a reskin.
    """

    path: str
    """Path of the file relative to the mod's data folder, with `/`."""

    status: FileUpdateStatus
    """What happened to the file."""

    output_path: Optional[str] = None
    """Path of the file in the new version, if the update moved it."""

    base_version: Optional[str] = None
    """Old version of the mod the reskin was recognized as based on."""

    base_score: Optional[float] = None
    """Share of the old version's characters found unchanged in the reskin (0 to 1)."""

    decisions: list[MergeDecision] = []
    """Decisions about the update's changes."""

    failures: list[WriteFailure] = []
    """Decisions that could not be written."""

    unverified: list[MergeDecision] = []
    """Written decisions whose result the check of the written file did not find."""

    reskin_changes: int = 0
    """Number of the reskin's own changes the update did not touch."""

    unmatched_base: list[str] = []
    """
    Labels of characters of the old version the reskin has no counterpart for, for
    example because the reskinner removed or rebuilt them.
    """

    reskin_script_diffs: dict[str, str] = {}
    """
    Labels of scripts that update and reskin both changed mapped to the unified diff of
    the reskin's changes (old version → reskin).
    """

    error: Optional[str] = None
    """Error that stopped the update of the file."""
