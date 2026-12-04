"""
Copyright (c) Cutleast
"""

from enum import Enum, auto


class StatusUpdate(Enum):
    """
    Enum for status updates, transmitted via Qt signals.
    """

    Ready = auto()
    """
    When applying or creating an update are ready.
    """

    Running = auto()
    """
    When applying or creating an update are running.
    """

    Failed = auto()
    """
    When applying or creating an update failed.
    """

    Successful = auto()
    """
    When applying or creating an update succeeded.
    """
