"""
Copyright (c) Modding Forge
"""

import logging
from pathlib import Path
from typing import Optional, override

from cutleast_core_lib.core.utilities.thread import Thread
from cutleast_core_lib.ui.widgets.browse_edit import BrowseLineEdit
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.config.config import Config
from core.update.change_formatter import ChangeFormatter
from core.update.merge.conflict_choice import ConflictChoice
from core.update.merge.merge_decision import MergeDecision
from core.update.merge.merge_policy import MergePolicy
from core.update.model.file_update_status import FileUpdateStatus
from core.update.model.update_result import UpdateResult
from core.update.report.update_report import UpdateReport
from core.update.update_service import UpdateService
from core.utilities.status_update import StatusUpdate

from .base_tab import BaseTab

_ApplyResult = tuple[UpdateResult, UpdateReport, Path]


class UpdaterWidget(BaseTab):
    """
    Tab that applies an update package to a reskin. After a run, it lists the
    conflicts; each can be decided differently and the update applied again.
    """

    log: logging.Logger = logging.getLogger("UpdaterWidget")

    __config: Config
    __service: UpdateService
    __thread: Optional[Thread[_ApplyResult]]
    __report_path: Optional[Path]
    __output_path: Optional[Path]
    __choice_boxes: dict[str, QComboBox]

    __package_entry: BrowseLineEdit
    __reskin_entry: BrowseLineEdit
    __output_entry: BrowseLineEdit
    __conflict_box: QComboBox
    __result_widget: QWidget
    __summary_label: QLabel
    __conflict_tree: QTreeWidget
    __reapply_button: QPushButton
    __report_button: QPushButton

    def __init__(self, config: Config, service: UpdateService) -> None:
        """
        Args:
            config (Config): General configuration.
            service (UpdateService): Applies updates.
        """

        super().__init__()

        self.__config = config
        self.__service = service
        self.__thread = None
        self.__report_path = None
        self.__output_path = None
        self.__choice_boxes = {}

        self.__init_ui()

        for entry in (self.__package_entry, self.__reskin_entry, self.__output_entry):
            entry.textChanged.connect(self.__validate)
        self.__reapply_button.clicked.connect(self.run)
        self.__report_button.clicked.connect(self.__open_report)

    def __init_ui(self) -> None:
        """
        Initializes the user interface.
        """

        vlayout = QVBoxLayout()
        vlayout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(vlayout)

        form = QFormLayout()
        vlayout.addLayout(form)

        self.__package_entry = BrowseLineEdit()
        self.__package_entry.setFileMode(QFileDialog.FileMode.ExistingFile)
        self.__package_entry.setNameFilters([self.tr("Update packages (*.zip)")])
        self.__package_entry.setPlaceholderText(
            self.tr("Update package (.zip or folder)")
        )
        form.addRow(self.tr("Update package:"), self.__package_entry)

        self.__reskin_entry = BrowseLineEdit()
        self.__reskin_entry.setFileMode(QFileDialog.FileMode.Directory)
        self.__reskin_entry.setPlaceholderText(
            self.tr("Reskin: mod folder, archive or SWF file")
        )
        form.addRow(self.tr("Reskin:"), self.__reskin_entry)

        self.__output_entry = BrowseLineEdit()
        self.__output_entry.setFileMode(QFileDialog.FileMode.Directory)
        self.__output_entry.setPlaceholderText(self.tr("Folder for the updated reskin"))
        form.addRow(self.tr("Output folder:"), self.__output_entry)

        self.__conflict_box = UpdaterWidget.__create_choice_box(self)
        self.__conflict_box.setItemText(
            self.__conflict_box.findData(ConflictChoice.Reskin),
            self.tr("Keep the reskin (not recommended)"),
        )
        self.__conflict_box.setCurrentIndex(
            self.__conflict_box.findData(self.__config.conflict_choice)
        )
        form.addRow(self.tr("Conflicts:"), self.__conflict_box)

        self.__init_result()
        vlayout.addWidget(self.__result_widget, 1)

    def __init_result(self) -> None:
        """
        Initializes the result area shown after a run.
        """

        self.__result_widget = QWidget()
        self.__result_widget.hide()
        vlayout = QVBoxLayout()
        vlayout.setContentsMargins(0, 0, 0, 0)
        self.__result_widget.setLayout(vlayout)

        self.__summary_label = QLabel()
        self.__summary_label.setWordWrap(True)
        vlayout.addWidget(self.__summary_label)

        self.__conflict_tree = QTreeWidget()
        self.__conflict_tree.setHeaderLabels(
            [self.tr("Conflict"), self.tr("Values"), self.tr("Winner")]
        )
        self.__conflict_tree.setRootIsDecorated(False)
        vlayout.addWidget(self.__conflict_tree, 1)

        hlayout = QHBoxLayout()
        vlayout.addLayout(hlayout)
        self.__reapply_button = QPushButton(self.tr("Apply again with these choices"))
        hlayout.addWidget(self.__reapply_button)
        self.__report_button = QPushButton(self.tr("Open report"))
        hlayout.addWidget(self.__report_button)
        hlayout.addStretch()

    def __validate(self) -> None:
        """
        Checks the input and tells whether the update can run.
        """

        package: Path = self.__package_entry.getPath(absolute=True)
        reskin: Path = self.__reskin_entry.getPath(absolute=True)
        self.valid_signal.emit(
            not self.__package_entry.isEmpty()
            and package.exists()
            and not self.__reskin_entry.isEmpty()
            and reskin.exists()
            and not self.__output_entry.isEmpty()
        )

    @override
    def run(self) -> None:
        package: Path = self.__package_entry.getPath(absolute=True)
        reskin: Path = self.__reskin_entry.getPath(absolute=True)
        output: Path = self.__output_entry.getPath(absolute=True)
        default: ConflictChoice = self.__conflict_box.currentData()
        policy = MergePolicy(
            default=default,
            choices={
                conflict_id: box.currentData()
                for conflict_id, box in self.__choice_boxes.items()
            },
        )
        self.__config.conflict_choice = default
        self.__output_path = output

        self.status_signal.emit(StatusUpdate.Running)
        self.__thread = Thread(
            lambda: self.__service.apply_update(package, reskin, output, policy),
            "UpdaterThread",
            self,
        )
        self.__thread.finished.connect(self.__on_done)
        self.__thread.start()

    def __on_done(self) -> None:
        """
        Shows the result of a run.
        """

        if self.__thread is None:
            self.status_signal.emit(StatusUpdate.Failed)
            return

        outcome: _ApplyResult | Exception = self.__thread.get_result()
        self.__thread = None
        if isinstance(outcome, Exception):
            self.log.error(f"Failed to apply the update: {outcome}", exc_info=outcome)
            self.status_signal.emit(StatusUpdate.Failed)
            QMessageBox.critical(
                QApplication.activeModalWidget(),
                self.tr("Update failed"),
                self.tr("Failed to apply the update: {0}").format(outcome),
            )
            return

        result, report, report_path = outcome
        self.__report_path = report_path
        self.__show_result(result, report)
        self.status_signal.emit(
            StatusUpdate.Failed if result.has_errors else StatusUpdate.Successful
        )
        self.__show_finished_dialog(result, report)

    def __show_finished_dialog(self, result: UpdateResult, report: UpdateReport) -> None:
        """
        Tells that the update finished and offers to open the report or the output.

        Args:
            result (UpdateResult): The result.
            report (UpdateReport): Its report.
        """

        dialog = QMessageBox(QApplication.activeModalWidget())
        dialog.setWindowTitle(self.tr("Update finished"))
        dialog.setIcon(
            QMessageBox.Icon.Warning
            if result.has_errors
            else QMessageBox.Icon.Information
        )
        dialog.setText(self.__describe_result(result, report))
        report_button = dialog.addButton(
            self.tr("Open report"), QMessageBox.ButtonRole.AcceptRole
        )
        folder_button = dialog.addButton(
            self.tr("Open output folder"), QMessageBox.ButtonRole.ActionRole
        )
        dialog.addButton(self.tr("Close"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(report_button)
        dialog.exec()

        if dialog.clickedButton() is report_button:
            self.__open_report()
        elif dialog.clickedButton() is folder_button and self.__output_path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.__output_path)))

    def __describe_result(self, result: UpdateResult, report: UpdateReport) -> str:
        """
        Args:
            result (UpdateResult): The result of a run.
            report (UpdateReport): Its report.

        Returns:
            str: Summary of the run for the user.
        """

        return self.tr(
            "{0} file(s) updated, {1} conflict(s), {2} problem(s). The updated reskin is "
            "in the output folder; the report lists what to check."
        ).format(
            sum(
                1
                for file in result.files
                if file.status != FileUpdateStatus.Excluded
                and (file.output_path or file.path) in result.outputs
            ),
            report.conflict_count,
            report.problem_count,
        )

    def __show_result(self, result: UpdateResult, report: UpdateReport) -> None:
        """
        Shows the summary and the conflicts of a run.

        Args:
            result (UpdateResult): The result.
            report (UpdateReport): Its report.
        """

        self.__summary_label.setText(self.__describe_result(result, report))

        self.__conflict_tree.clear()
        previous: dict[str, ConflictChoice] = {
            conflict_id: box.currentData()
            for conflict_id, box in self.__choice_boxes.items()
        }
        self.__choice_boxes = {}
        for file in report.files:
            for decision in file.conflicts:
                self.__add_conflict(file.path, decision, previous)

        self.__reapply_button.setEnabled(bool(self.__choice_boxes))
        self.__result_widget.show()

    def __add_conflict(
        self, path: str, decision: MergeDecision, previous: dict[str, ConflictChoice]
    ) -> None:
        """
        Lists a conflict with a box to choose its winner.

        Args:
            path (str): Path of the conflict's file.
            decision (MergeDecision): The conflict.
            previous (dict[str, ConflictChoice]): Choices of the previous run.
        """

        if decision.conflict_id is None:
            return

        values: str = ChangeFormatter.format_conflict(
            decision.field, decision.base, decision.update, decision.reskin, str
        )
        item = QTreeWidgetItem(
            [f"{path}: {decision.label} ({decision.field})", values, ""]
        )
        item.setToolTip(1, values)
        self.__conflict_tree.addTopLevelItem(item)

        box: QComboBox = UpdaterWidget.__create_choice_box(self)
        choice: ConflictChoice = previous.get(
            decision.conflict_id,
            ConflictChoice.Update if decision.outcome.writes else ConflictChoice.Reskin,
        )
        box.setCurrentIndex(box.findData(choice))
        self.__conflict_tree.setItemWidget(item, 2, box)
        self.__choice_boxes[decision.conflict_id] = box

    def __open_report(self) -> None:
        """
        Opens the report of the last run.
        """

        if self.__report_path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.__report_path)))

    @override
    def cancel(self) -> None:
        if self.__thread is not None:
            self.__thread.terminate()
            self.__thread = None

        self.status_signal.emit(StatusUpdate.Ready)
        self.log.warning("Update cancelled.")

    @staticmethod
    def __create_choice_box(widget: QWidget) -> QComboBox:
        """
        Args:
            widget (QWidget): Widget that translates the texts.

        Returns:
            QComboBox: A box to choose the winner of conflicts.
        """

        box = QComboBox()
        box.addItem(widget.tr("Update wins"), ConflictChoice.Update)
        box.addItem(widget.tr("Keep the reskin"), ConflictChoice.Reskin)

        return box
