"""
Copyright (c) Modding Forge
"""

import logging
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, override

from cutleast_core_lib.core.utilities.thread import Thread
from cutleast_core_lib.ui.widgets.browse_edit import BrowseLineEdit
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from core.mod.version_detector import VersionDetector
from core.update.model.update_bundle import UpdateBundle
from core.update.model.update_package import UpdatePackage
from core.update.update_service import UpdateService
from core.utilities.status_update import StatusUpdate

from .base_tab import BaseTab


class UpdateCreatorWidget(BaseTab):
    """
    Tab that creates an update package from old versions of a mod and its new version.
    """

    PATH_COLUMN: int = 0
    """Column of the old versions' paths."""

    VERSION_COLUMN: int = 1
    """Column of the old versions' versions, editable."""

    log: logging.Logger = logging.getLogger("UpdateCreatorWidget")

    __service: UpdateService
    __thread: Optional[Thread[UpdateBundle]]

    __name_entry: QLineEdit
    __old_tree: QTreeWidget
    __add_file_button: QPushButton
    __add_folder_button: QPushButton
    __remove_button: QPushButton
    __new_entry: BrowseLineEdit
    __new_version_entry: QLineEdit
    __output_entry: BrowseLineEdit

    def __init__(self, service: UpdateService) -> None:
        """
        Args:
            service (UpdateService): Creates updates.
        """

        super().__init__()

        self.__service = service
        self.__thread = None

        self.__init_ui()

        self.__add_file_button.clicked.connect(self.__add_files)
        self.__add_folder_button.clicked.connect(self.__add_folder)
        self.__remove_button.clicked.connect(self.__remove_selected)
        self.__old_tree.itemChanged.connect(self.__validate)
        self.__new_entry.textChanged.connect(self.__on_new_changed)
        self.__new_version_entry.textChanged.connect(self.__validate)
        self.__output_entry.textChanged.connect(self.__validate)

    def __init_ui(self) -> None:
        """
        Initializes the user interface.
        """

        vlayout = QVBoxLayout()
        vlayout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(vlayout)

        form = QFormLayout()
        vlayout.addLayout(form)

        self.__name_entry = QLineEdit()
        self.__name_entry.setPlaceholderText(self.tr("Read from the new version's name"))
        form.addRow(self.tr("Mod name:"), self.__name_entry)

        self.__old_tree = QTreeWidget()
        self.__old_tree.setHeaderLabels([self.tr("Old version"), self.tr("Version")])
        self.__old_tree.setRootIsDecorated(False)
        self.__old_tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        form.addRow(self.tr("Old versions:"), self.__old_tree)

        buttons = QHBoxLayout()
        self.__add_file_button = QPushButton(self.tr("Add archives or SWF files..."))
        buttons.addWidget(self.__add_file_button)
        self.__add_folder_button = QPushButton(self.tr("Add mod folder..."))
        buttons.addWidget(self.__add_folder_button)
        self.__remove_button = QPushButton(self.tr("Remove"))
        buttons.addWidget(self.__remove_button)
        buttons.addStretch()
        form.addRow("", buttons)

        new_layout = QHBoxLayout()
        self.__new_entry = BrowseLineEdit()
        self.__new_entry.setFileMode(QFileDialog.FileMode.Directory)
        self.__new_entry.setPlaceholderText(
            self.tr("New version: mod folder, archive or SWF file")
        )
        new_layout.addWidget(self.__new_entry, 1)
        self.__new_version_entry = QLineEdit()
        self.__new_version_entry.setPlaceholderText(self.tr("Version"))
        self.__new_version_entry.setMaximumWidth(140)
        new_layout.addWidget(self.__new_version_entry)
        form.addRow(self.tr("New version:"), new_layout)

        self.__output_entry = BrowseLineEdit()
        self.__output_entry.setFileMode(QFileDialog.FileMode.AnyFile)
        self.__output_entry.setNameFilters([self.tr("Update packages (*.zip)")])
        self.__output_entry.setPlaceholderText(self.tr("Update package to write (.zip)"))
        form.addRow(self.tr("Output:"), self.__output_entry)

    def __add_files(self) -> None:
        """
        Adds old versions from archives or SWF files.
        """

        paths, _ = QFileDialog.getOpenFileNames(
            self,
            self.tr("Add old versions"),
            filter=self.tr("Mods (*.zip *.7z *.rar *.swf)"),
        )
        for path in paths:
            self.__add_old_version(Path(path))

    def __add_folder(self) -> None:
        """
        Adds an old version from a mod folder.
        """

        path: str = QFileDialog.getExistingDirectory(self, self.tr("Add old version"))
        if path:
            self.__add_old_version(Path(path))

    def __add_old_version(self, path: Path) -> None:
        """
        Lists an old version with its version read from its name.

        Args:
            path (Path): The old version.
        """

        name: str = path.stem if path.is_file() else path.name
        item = QTreeWidgetItem([str(path), VersionDetector.detect(name) or ""])
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        self.__old_tree.addTopLevelItem(item)
        self.__validate()

    def __remove_selected(self) -> None:
        """
        Removes the selected old versions.
        """

        for item in self.__old_tree.selectedItems():
            self.__old_tree.takeTopLevelItem(self.__old_tree.indexOfTopLevelItem(item))

        self.__validate()

    def __on_new_changed(self) -> None:
        """
        Reads the new version's version from its name, unless one was entered.
        """

        path: Path = self.__new_entry.getPath(absolute=True)
        if not self.__new_version_entry.text().strip():
            detected: Optional[str] = VersionDetector.detect(path.name)
            if detected is not None:
                self.__new_version_entry.setText(detected)

        self.__validate()

    def __get_old_versions(self) -> list[tuple[Path, Optional[str]]]:
        """
        Returns:
            list[tuple[Path, Optional[str]]]: The listed old versions with their
                versions.
        """

        versions: list[tuple[Path, Optional[str]]] = []
        for index in range(self.__old_tree.topLevelItemCount()):
            item: Optional[QTreeWidgetItem] = self.__old_tree.topLevelItem(index)
            if item is None:
                continue

            version: str = item.text(UpdateCreatorWidget.VERSION_COLUMN).strip()
            versions.append(
                (Path(item.text(UpdateCreatorWidget.PATH_COLUMN)), version or None)
            )

        return versions

    def __validate(self) -> None:
        """
        Checks the input and tells whether the update can be created.
        """

        old_versions: list[tuple[Path, Optional[str]]] = self.__get_old_versions()
        self.valid_signal.emit(
            bool(old_versions)
            and all(path.exists() and version for path, version in old_versions)
            and not self.__new_entry.isEmpty()
            and self.__new_entry.getPath(absolute=True).exists()
            and bool(self.__new_version_entry.text().strip())
            and not self.__output_entry.isEmpty()
        )

    @override
    def run(self) -> None:
        old_versions: list[tuple[Path, Optional[str]]] = self.__get_old_versions()
        new_version: tuple[Path, Optional[str]] = (
            self.__new_entry.getPath(absolute=True),
            self.__new_version_entry.text().strip() or None,
        )
        output: Path = self.__output_entry.getPath(absolute=True)
        name: Optional[str] = self.__name_entry.text().strip() or None

        self.status_signal.emit(StatusUpdate.Running)
        self.__thread = Thread(
            lambda: self.__service.create_update(
                old_versions, new_version, output, name
            ),
            "UpdateCreatorThread",
            self,
        )
        self.__thread.finished.connect(lambda: self.__on_done(output))
        self.__thread.start()

    def __on_done(self, output: Path) -> None:
        """
        Reports the result of a run.

        Args:
            output (Path): The written package.
        """

        if self.__thread is None:
            self.status_signal.emit(StatusUpdate.Failed)
            return

        outcome: UpdateBundle | Exception = self.__thread.get_result()
        self.__thread = None
        if isinstance(outcome, Exception):
            self.log.error(f"Failed to create the update: {outcome}", exc_info=outcome)
            self.status_signal.emit(StatusUpdate.Failed)
            QMessageBox.critical(
                QApplication.activeModalWidget(),
                self.tr("Update creation failed"),
                self.tr("Failed to create the update: {0}").format(outcome),
            )
            return

        self.status_signal.emit(StatusUpdate.Successful)

        dialog = QMessageBox(QApplication.activeModalWidget())
        dialog.setWindowTitle(self.tr("Update created"))
        dialog.setIcon(QMessageBox.Icon.Information)
        dialog.setText(
            self.tr(
                "Update package for {0} {1} written to '{2}'. Its summary lists the "
                "changes."
            ).format(outcome.package.mod_name, outcome.package.target_version, output)
        )
        summary_button = dialog.addButton(
            self.tr("Open summary"), QMessageBox.ButtonRole.AcceptRole
        )
        package_button = dialog.addButton(
            self.tr("Show package"), QMessageBox.ButtonRole.ActionRole
        )
        dialog.addButton(self.tr("Close"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(summary_button)
        dialog.exec()

        if dialog.clickedButton() is summary_button:
            UpdateCreatorWidget.__open_summary(outcome)
        elif dialog.clickedButton() is package_button:
            UpdateCreatorWidget.__show_in_explorer(output)

    @staticmethod
    def __open_summary(bundle: UpdateBundle) -> None:
        """
        Opens the summary of a package, written to a temporary file.

        Args:
            bundle (UpdateBundle): The package.
        """

        folder = Path(tempfile.gettempdir()) / "DIU"
        folder.mkdir(exist_ok=True)
        summary: Path = folder / (
            f"{bundle.package.mod_name} {bundle.package.target_version} "
            f"{UpdatePackage.SUMMARY_NAME}"
        )
        summary.write_bytes(bundle.contents[UpdatePackage.SUMMARY_NAME])
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(summary)))

    @staticmethod
    def __show_in_explorer(path: Path) -> None:
        """
        Shows a file or folder in the file explorer, selected.

        Args:
            path (Path): The file or folder.
        """

        if sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{path}"])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    @override
    def cancel(self) -> None:
        if self.__thread is not None:
            self.__thread.terminate()
            self.__thread = None

        self.status_signal.emit(StatusUpdate.Ready)
        self.log.warning("Update creation cancelled.")
