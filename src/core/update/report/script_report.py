"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from core.update.merge.merge_outcome import MergeOutcome


class ScriptReport(BaseModel, frozen=True):
    """
    Script the update changed, with the update's changes and, if the reskin changed it
    as well, the reskin's changes.
    """

    label: str
    """Readable name of the script."""

    outcome: MergeOutcome
    """What happened to the script."""

    written: bool
    """Whether the reskin's script was changed."""

    update_diff: str
    """Unified diff of the update's changes (old → new version)."""

    reskin_diff: Optional[str] = None
    """Unified diff of the reskin's changes (old version → reskin), on conflicts."""
