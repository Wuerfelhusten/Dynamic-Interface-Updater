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
