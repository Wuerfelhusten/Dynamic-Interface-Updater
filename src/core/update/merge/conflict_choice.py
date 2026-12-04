"""
Copyright (c) Modding Forge
"""

from enum import StrEnum


class ConflictChoice(StrEnum):
    """
    Side that wins when the update and the reskin changed an element differently.
    """

    Update = "update"
    """The update's change is applied."""

    Reskin = "reskin"
    """The reskin's version is kept."""
