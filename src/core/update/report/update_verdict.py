"""
Copyright (c) Modding Forge
"""

from enum import StrEnum


class UpdateVerdict(StrEnum):
    """
    Overall result of updating a reskin, like a traffic light.
    """

    Clean = "clean"
    """Everything worked; nothing is left to do."""

    Check = "check"
    """The reskin is updated and works, but some parts need a look or restyling."""

    Failed = "failed"
    """The reskin could not be updated safely; nothing was written."""
