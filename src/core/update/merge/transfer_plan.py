"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel

from .merge_decision import MergeDecision


class TransferPlan(BaseModel, frozen=True):
    """
    Changes of a reskin that are written into the new version of a file. The decisions
    have swapped sides: their `update` value is the reskin's, their `reskin` value the
    new version's.
    """

    transfers: list[MergeDecision]
    """The changes to write."""

    restored: list[MergeDecision] = []
    """
    Colors, sizes and scaling grids to write that only the update changed, for graphics
    that are the reskin's.
    """

    skipped: list[MergeDecision]
    """Changes the update does not touch that are left out because scripts need them."""
