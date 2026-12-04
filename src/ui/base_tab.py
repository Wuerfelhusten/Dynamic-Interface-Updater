"""
Copyright (c) Cutleast
"""

from abc import abstractmethod
from typing import override

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from core.utilities.status_update import StatusUpdate


class BaseTab(QWidget):
    """
    Common base class of the tabs that apply and create updates.
    """

    status_signal = Signal(StatusUpdate)
    """
    Signal emitted everytime there is a status update.

    Args:
        StatusUpdate: The status update to reflect in the UI.
    """

    valid_signal = Signal(bool)
    """
    Signal emitted everytime the validation status of the user input changes.
    
    Args:
        bool: Whether the user input is valid.
    """

    @override
    def __init__(self) -> None:
        super().__init__()

        self.setObjectName("transparent")

    @abstractmethod
    def run(self) -> None:
        """
        Runs the process of this widget.
        """

    @abstractmethod
    def cancel(self) -> None:
        """
        Cancels the currently running process, if any.
        """
