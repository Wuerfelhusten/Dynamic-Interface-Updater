"""
Copyright (c) Modding Forge
"""

import logging
from html import escape
from pathlib import Path
from typing import Optional, override

from cutleast_core_lib.core.utilities.thread import Thread
from cutleast_core_lib.ui.widgets.browse_edit import BrowseLineEdit
from PySide6.QtCore import QMargins, QUrl
from PySide6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.update.change_formatter import ChangeFormatter
from core.update.merge.conflict_choice import ConflictChoice
from core.update.merge.merge_decision import MergeDecision
from core.update.merge.merge_policy import MergePolicy
from core.update.merge.script_conflict import ScriptConflict
from core.update.model.update_result import UpdateResult
from core.update.package_library import PackageLibrary
from core.update.report.report_texts import ReportTexts
from core.update.report.update_report import UpdateReport
from core.update.report.update_verdict import UpdateVerdict
from core.update.script_choice_store import ScriptChoiceStore
from core.update.update_package_file import UpdatePackageFile
from core.update.update_service import UpdateService
from core.utilities.status_update import StatusUpdate

from .base_tab import BaseTab
from .script_conflict_dialog import ScriptConflictDialog

_ApplyResult = tuple[UpdateResult, UpdateReport, Path]


class UpdaterWidget(BaseTab):
    """
    Tab that updates a reskin: drop it into the window and run. The update package is
    found by itself if it lies in the folder with packages. After a run, it shows like
    a traffic light whether the reskin is done, needs a look or was left unchanged, and
    lists the conflicts; each can be decided differently and the update applied again.
    Conflicts in scripts are compared and decided in a dialog, function by function.
    """

    OUTPUT_SUFFIX: str = " (updated)"
    """Suffix of the suggested output folder, next to the reskin."""

    WINNER_WIDTH: int = 180
    """Width of the column with the winners of conflicts."""

    ROW_PADDING: int = 10
    """Space around the buttons in the list of conflicts, in pixels."""

    VERDICT_COLORS: dict[UpdateVerdict, str] = {
        UpdateVerdict.Clean: "#3fb950",
        UpdateVerdict.Check: "#e0b422",
        UpdateVerdict.Failed: "#e05555",
    }
    """Colors of the traffic light."""

    VERDICT_ICONS: dict[UpdateVerdict, QMessageBox.Icon] = {
        UpdateVerdict.Clean: QMessageBox.Icon.Information,
        UpdateVerdict.Check: QMessageBox.Icon.Warning,
        UpdateVerdict.Failed: QMessageBox.Icon.Critical,
    }
    """Icons of the dialog shown after a run."""

    log: logging.Logger = logging.getLogger("UpdaterWidget")

    __service: UpdateService
    __choice_store: ScriptChoiceStore
    __thread: Optional[Thread[_ApplyResult]]
    __report_path: Optional[Path]
    __output_path: Optional[Path]
    __choice_boxes: dict[str, QComboBox]

    __package_entry: BrowseLineEdit
    __reskin_entry: BrowseLineEdit
    __output_entry: BrowseLineEdit
    __result_widget: QWidget
    __summary_label: QLabel
    __conflict_tree: QTreeWidget
    __reapply_button: QPushButton
    __report_button: QPushButton

    def __init__(self, service: UpdateService, choice_store: ScriptChoiceStore) -> None:
        """
        Args:
            service (UpdateService): Applies updates.
            choice_store (ScriptChoiceStore): Remembers decisions about scripts.
        """

        super().__init__()

        self.__service = service
        self.__choice_store = choice_store
        self.__thread = None
        self.__report_path = None
        self.__output_path = None
        self.__choice_boxes = {}

        self.__init_ui()

        for entry in (self.__package_entry, self.__reskin_entry, self.__output_entry):
            # Dropped files are handled by the whole tab.
            entry.setAcceptDrops(False)
            entry.textChanged.connect(self.__validate)
        self.__reskin_entry.textChanged.connect(self.__suggest_output)
        for entry in (self.__package_entry, self.__reskin_entry):
            entry.textChanged.connect(self.__clear_result)
        self.setAcceptDrops(True)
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

        self.__reskin_entry = BrowseLineEdit()
        self.__reskin_entry.setFileMode(QFileDialog.FileMode.Directory)
        self.__reskin_entry.setPlaceholderText(
            self.tr("Drop your reskin here: mod folder, archive or SWF file")
        )
        form.addRow(self.tr("Reskin:"), self.__reskin_entry)

        self.__output_entry = BrowseLineEdit()
        self.__output_entry.setFileMode(QFileDialog.FileMode.Directory)
        self.__output_entry.setPlaceholderText(self.tr("Folder for the updated reskin"))
        form.addRow(self.tr("Output folder:"), self.__output_entry)

        self.__package_entry = BrowseLineEdit()
        self.__package_entry.setFileMode(QFileDialog.FileMode.ExistingFile)
        self.__package_entry.setNameFilters([self.tr("Update packages (*.zip)")])
        self.__package_entry.setPlaceholderText(
            self.tr('Found automatically in the folder "{0}" next to DIU').format(
                PackageLibrary.FOLDER_NAME
            )
        )
        form.addRow(self.tr("Update package:"), self.__package_entry)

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
        header: QHeaderView = self.__conflict_tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(2, UpdaterWidget.WINNER_WIDTH)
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
            (self.__package_entry.isEmpty() or package.exists())
            and not self.__reskin_entry.isEmpty()
            and reskin.exists()
            and not self.__output_entry.isEmpty()
        )

    def __suggest_output(self) -> None:
        """
        Suggests an output folder next to the reskin. A new reskin always gets a new
        one, so that it does not end up in the folder of the previous one.
        """

        if self.__reskin_entry.isEmpty():
            return

        reskin: Path = self.__reskin_entry.getPath(absolute=True)
        name: str = reskin.stem if reskin.is_file() else reskin.name
        self.__output_entry.setPath(reskin.with_name(name + UpdaterWidget.OUTPUT_SUFFIX))

    def __clear_result(self) -> None:
        """
        Forgets the result of the previous run, whose choices only fit its input.
        """

        self.__choice_boxes = {}
        self.__conflict_tree.clear()
        self.__result_widget.hide()

    @override
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    @override
    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue

            path = Path(url.toLocalFile())
            entry: BrowseLineEdit = (
                self.__package_entry
                if UpdatePackageFile.is_package(path)
                else self.__reskin_entry
            )
            entry.setPath(path)

        event.acceptProposedAction()

    @override
    def run(self) -> None:
        package: Optional[Path] = (
            None
            if self.__package_entry.isEmpty()
            else self.__package_entry.getPath(absolute=True)
        )
        reskin: Path = self.__reskin_entry.getPath(absolute=True)
        output: Path = self.__output_entry.getPath(absolute=True)
        policy = MergePolicy(
            choices={
                conflict_id: box.currentData()
                for conflict_id, box in self.__choice_boxes.items()
            },
            script_choices=self.__choice_store.choices,
        )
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
        self.__show_result(report)
        self.status_signal.emit(
            StatusUpdate.Failed if report.has_failed else StatusUpdate.Successful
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
        dialog.setIcon(UpdaterWidget.VERDICT_ICONS[ReportTexts.get_verdict(report)])
        dialog.setText(UpdaterWidget.__describe_report(report))
        report_button = dialog.addButton(
            self.tr("Open report"), QMessageBox.ButtonRole.AcceptRole
        )
        folder_button: Optional[QPushButton] = None
        if result.outputs:
            folder_button = dialog.addButton(
                self.tr("Open output folder"), QMessageBox.ButtonRole.ActionRole
            )
        dialog.addButton(self.tr("Close"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(report_button)
        dialog.exec()

        if dialog.clickedButton() is report_button:
            self.__open_report()
        elif (
            folder_button is not None
            and dialog.clickedButton() is folder_button
            and self.__output_path is not None
        ):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.__output_path)))

    @staticmethod
    def __describe_report(report: UpdateReport) -> str:
        """
        Args:
            report (UpdateReport): Report of a run.

        Returns:
            str: Summary of the run for the user, as rich text.
        """

        items: str = "".join(
            f"<li>{escape(check)}</li>" for check in ReportTexts.list_checks(report)
        )
        text: str = f"<b>{escape(ReportTexts.describe_verdict(report))}</b>"

        return f"{text}<ul>{items}</ul>" if items else text

    def __show_result(self, report: UpdateReport) -> None:
        """
        Shows the summary and the conflicts of a run.

        Args:
            report (UpdateReport): Report of the run.
        """

        color: str = UpdaterWidget.VERDICT_COLORS[ReportTexts.get_verdict(report)]
        self.__summary_label.setText(
            f'<span style="color: {color}; font-size: 20pt">●</span> '
            f"{UpdaterWidget.__describe_report(report)}"
        )

        self.__conflict_tree.clear()
        previous: dict[str, ConflictChoice] = {
            conflict_id: box.currentData()
            for conflict_id, box in self.__choice_boxes.items()
        }
        self.__choice_boxes = {}
        for file in report.files:
            for decision in [*file.conflicts, *file.decided_scripts]:
                if decision.script_conflicts:
                    for conflict in decision.script_conflicts:
                        self.__add_script_conflict(file.path, decision, conflict)
                else:
                    self.__add_conflict(file.path, decision, previous)

        has_conflicts: bool = self.__conflict_tree.topLevelItemCount() > 0
        self.__conflict_tree.setVisible(has_conflicts)
        self.__reapply_button.setVisible(has_conflicts)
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
            [f"{path}: {decision.label} ({decision.subject})", values, ""]
        )
        item.setToolTip(0, item.text(0))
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

    def __add_script_conflict(
        self, path: str, decision: MergeDecision, conflict: ScriptConflict
    ) -> None:
        """
        Lists a conflict in a script with a button to compare and decide it.

        Args:
            path (str): Path of the conflict's file.
            decision (MergeDecision): Decision about the script.
            conflict (ScriptConflict): The conflict.
        """

        item = QTreeWidgetItem([f"{path}: {decision.label}", conflict.name, ""])
        item.setToolTip(0, item.text(0))
        item.setToolTip(1, item.text(1))
        self.__conflict_tree.addTopLevelItem(item)

        button = QPushButton(self.__describe_choice(conflict))
        button.setToolTip(self.tr("Compare both changes and decide"))
        button.clicked.connect(
            lambda: self.__decide_script_conflict(path, decision, conflict, button)
        )
        self.__conflict_tree.setItemWidget(item, 2, button)
        # The size is only right with the style of the window.
        button.ensurePolished()
        item.setSizeHint(
            2, button.sizeHint().grownBy(QMargins(0, UpdaterWidget.ROW_PADDING, 0, 0))
        )

    def __decide_script_conflict(
        self,
        path: str,
        decision: MergeDecision,
        conflict: ScriptConflict,
        button: QPushButton,
    ) -> None:
        """
        Lets the user decide a conflict in a script and remembers the decision.

        Args:
            path (str): Path of the conflict's file.
            decision (MergeDecision): Decision about the script.
            conflict (ScriptConflict): The conflict.
            button (QPushButton): Button that shows the decision.
        """

        current: ScriptConflict = conflict.model_copy(
            update={"choice": self.__choice_store.choices.get(conflict.key)}
        )
        dialog = ScriptConflictDialog(path, decision.label, current, self)
        if dialog.exec() == ScriptConflictDialog.DialogCode.Accepted:
            self.__choice_store.add(conflict.key, dialog.code)
            button.setText(
                self.__describe_choice(
                    conflict.model_copy(update={"choice": dialog.code})
                )
            )

    def __describe_choice(self, conflict: ScriptConflict) -> str:
        """
        Args:
            conflict (ScriptConflict): A conflict in a script.

        Returns:
            str: Text of its button: how it is decided.
        """

        if conflict.choice is None:
            return self.tr("Compare and decide…")
        if conflict.choice == conflict.update:
            return self.tr("Update taken")
        if conflict.choice == conflict.reskin:
            return self.tr("Yours kept")

        return self.tr("Edited by you")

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
