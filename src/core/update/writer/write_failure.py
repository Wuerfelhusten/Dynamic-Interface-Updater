"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel

from core.update.merge.merge_decision import MergeDecision


class WriteFailure(BaseModel, frozen=True):
    """
    Decision that could not be written into the reskin.
    """

    decision: MergeDecision
    """The decision."""

    reason: str
    """Why it could not be written."""

    kept: bool = False
    """
    Whether the reskin's version was kept on purpose, like a part the update removes
    that the reskin still uses; such decisions are no errors.
    """
