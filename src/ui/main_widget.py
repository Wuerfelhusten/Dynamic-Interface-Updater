"""
Copyright (c) Cutleast
"""

import logging
from pathlib import Path
from typing import override

from cutleast_core_lib.core.utilities.logger import Logger
from cutleast_core_lib.ui.widgets.copy_button import CopyButton
from PySide6.QtCore import Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.config.config import Config
from core.update.script_choice_store import ScriptChoiceStore
from core.update.update_service import UpdateService
from core.utilities.status_update import StatusUpdate

from .base_tab import BaseTab
from .update_creator_widget import UpdateCreatorWidget
from .updater_widget import UpdaterWidget


class MainWidget(QWidget):
    """
    Class for main widget.
    """

    log: logging.Logger = logging.getLogger("MainWidget")

    logger: Logger
    config: Config
    service: UpdateService
    choice_store: ScriptChoiceStore

    __vlayout: QVBoxLayout

    __tab_widget: QTabWidget
    __updater_widget: UpdaterWidget
    __update_creator_widget: UpdateCreatorWidget
    __valid_tabs: dict[int, bool]
    __protocol_widget: QTextEdit
    __progress_bar: QProgressBar
    __run_button: QPushButton

    log_signal = Signal(str)
    incr_progress_signal = Signal()

    def __init__(
        self,
        logger: Logger,
        config: Config,
        tool_version: str,
        data_path: Path,
    ) -> None:
        """
        Args:
            logger (Logger): Application logger.
            config (Config): General configuration.
            tool_version (str): Version of DIU.
            data_path (Path): Folder for the data of DIU.
        """

        super().__init__()

        self.logger = logger
        self.config = config
        self.service = UpdateService(tool_version)
        self.choice_store = ScriptChoiceStore(data_path / ScriptChoiceStore.FILE_NAME)
        self.__valid_tabs = {}

        self.__init_ui()

        for index, tab in enumerate(
            (self.__updater_widget, self.__update_creator_widget)
        ):
            tab.status_signal.connect(self.__handle_status_update)
            tab.valid_signal.connect(
                lambda valid, index=index: self.__set_tab_valid(index, valid)
            )
        self.__tab_widget.currentChanged.connect(lambda _: self.__update_run_button())
        self.logger.set_callback(self.log_signal.emit)
        self.log_signal.connect(self.__handle_log_message)
        self.incr_progress_signal.connect(
            lambda: self.__progress_bar.setValue(self.__progress_bar.value() + 1)
        )

    def __init_ui(self) -> None:
        self.__vlayout = QVBoxLayout()
        self.setLayout(self.__vlayout)

        self.__init_header()
        self.__init_protocol_widget()
        self.__init_progress_bar()
        self.__init_footer()

    def __init_header(self) -> None:
        self.__tab_widget = QTabWidget()
        self.__tab_widget.tabBar().setExpanding(True)
        self.__tab_widget.tabBar().setDocumentMode(True)
        self.__vlayout.addWidget(self.__tab_widget)

        self.__updater_widget = UpdaterWidget(self.service, self.choice_store)
        self.__tab_widget.addTab(self.__updater_widget, self.tr("Apply Update"))

        self.__update_creator_widget = UpdateCreatorWidget(self.service)
        self.__tab_widget.addTab(self.__update_creator_widget, self.tr("Create Update"))

    def __init_protocol_widget(self) -> None:
        self.__protocol_widget = QTextEdit()
        self.__protocol_widget.setReadOnly(True)
        self.__protocol_widget.setObjectName("monospace")
        self.__handle_log_message(self.logger.get_content())
        self.__vlayout.addWidget(self.__protocol_widget, 1)

    def __init_progress_bar(self) -> None:
        self.__progress_bar = QProgressBar()
        self.__progress_bar.setRange(0, 1)
        self.__progress_bar.setTextVisible(False)
        self.__progress_bar.setFixedHeight(4)
        self.__vlayout.addWidget(self.__progress_bar)

    def __init_footer(self) -> None:
        hlayout = QHBoxLayout()
        self.__vlayout.addLayout(hlayout)

        self.__run_button = QPushButton("Run!")
        self.__run_button.setObjectName("primary")
        self.__run_button.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.__run_button.clicked.connect(self.__run)
        self.__run_button.setEnabled(False)
        hlayout.addWidget(self.__run_button)

        copy_log_button = CopyButton()
        copy_log_button.setToolTip("Copy Log to Clipboard")
        copy_log_button.clicked.connect(
            lambda: QApplication.clipboard().setText(
                self.__protocol_widget.toPlainText()
            )
        )
        hlayout.addWidget(copy_log_button)

    def __set_tab_valid(self, index: int, valid: bool) -> None:
        """
        Records whether the input of a tab is valid.

        Args:
            index (int): Index of the tab.
            valid (bool): Whether its input is valid.
        """

        self.__valid_tabs[index] = valid
        self.__update_run_button()

    def __update_run_button(self) -> None:
        """
        Enables the run button if the current tab's input is valid.
        """

        self.__run_button.setEnabled(
            self.__valid_tabs.get(self.__tab_widget.currentIndex(), False)
        )

    def __handle_log_message(self, text: str) -> None:
        """
        Appends log text at the end, regardless of where the user clicked into the log.

        Args:
            text (str): The log text.
        """

        self.__protocol_widget.moveCursor(QTextCursor.MoveOperation.End)
        self.__protocol_widget.insertPlainText(text)
        self.__protocol_widget.moveCursor(QTextCursor.MoveOperation.End)

    def __run(self) -> None:
        current_widget: QWidget = self.__tab_widget.currentWidget()

        if isinstance(current_widget, BaseTab):
            current_widget.run()

    def __cancel(self) -> None:
        current_widget: QWidget = self.__tab_widget.currentWidget()

        if isinstance(current_widget, BaseTab):
            current_widget.cancel()

    def __handle_status_update(self, status_update: StatusUpdate) -> None:
        match status_update:
            case StatusUpdate.Running:
                self.__progress_bar.setRange(0, 0)
                self.__progress_bar.setProperty("failed", False)

                self.__run_button.setText("Cancel")
                self.__run_button.setObjectName("")
                self.__run_button.clicked.disconnect()
                self.__run_button.clicked.connect(self.__cancel)

                self.__tab_widget.setDisabled(True)

            case StatusUpdate.Successful | StatusUpdate.Ready | StatusUpdate.Failed:
                self.__progress_bar.setRange(0, 1)
                self.__progress_bar.setValue(1)

                if status_update == StatusUpdate.Failed:
                    self.__progress_bar.setProperty("failed", True)

                self.__run_button.setText("Run!")
                self.__run_button.setObjectName("primary")
                self.__run_button.clicked.disconnect()
                self.__run_button.clicked.connect(self.__run)

                self.__tab_widget.setDisabled(False)
                self.__update_run_button()

        self.update()

    @override
    def update(self) -> None:  # type: ignore
        self.style().unpolish(self)
        self.style().polish(self)

        self.__progress_bar.style().unpolish(self.__progress_bar)
        self.__progress_bar.style().polish(self.__progress_bar)

        self.__run_button.style().unpolish(self.__run_button)
        self.__run_button.style().polish(self.__run_button)

        super().update()
