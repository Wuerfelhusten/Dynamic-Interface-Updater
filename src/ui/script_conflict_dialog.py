"""
Copyright (c) Modding Forge
"""

from itertools import takewhile
from typing import Optional, override

from cutleast_core_lib.ui.widgets.action_script_highlighter import (
    ActionScriptHighlighter,
)
from cutleast_core_lib.ui.widgets.line_number_text_edit import LineNumberTextEdit
from cutleast_core_lib.ui.widgets.text_diff_view import TextDiffView
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QShowEvent, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.update.merge.script_conflict import ScriptConflict
from core.update.script_choice_checker import ScriptChoiceChecker


class ScriptConflictDialog(QDialog):
    """
    Shows how the update and the reskin changed a function and lets the user take one of
    both or write the result. Code that can not be compiled is not accepted.
    """

    ERROR_COLOR: str = "#e05555"
    """Color of the message about code that can not be used."""

    __conflict: ScriptConflict

    __tab_widget: QTabWidget
    __result_edit: LineNumberTextEdit
    __result_highlighter: ActionScriptHighlighter
    __hint_label: QLabel
    __update_button: QPushButton
    __reskin_button: QPushButton
    __accept_button: QPushButton
    __cancel_button: QPushButton

    def __init__(
        self, path: str, script: str, conflict: ScriptConflict, parent: Optional[QWidget]
    ) -> None:
        """
        Args:
            path (str): Path of the file.
            script (str): Readable name of the script.
            conflict (ScriptConflict): The conflict to decide.
            parent (Optional[QWidget]): Parent widget.
        """

        super().__init__(parent)

        self.__conflict = conflict

        self.__init_ui(path, script)

        self.__tab_widget.currentChanged.connect(lambda _: self.__show_changes())
        self.__result_edit.textChanged.connect(self.__update_hint)
        self.__update_button.clicked.connect(
            lambda: self.__result_edit.setPlainText(conflict.update)
        )
        self.__reskin_button.clicked.connect(
            lambda: self.__result_edit.setPlainText(conflict.reskin)
        )
        self.__accept_button.clicked.connect(self.accept)
        self.__cancel_button.clicked.connect(self.reject)

        self.__result_edit.setPlainText(
            conflict.update if conflict.choice is None else conflict.choice
        )
        self.__update_hint()

    @property
    def code(self) -> str:
        """The code the user decided for."""

        return self.__result_edit.toPlainText()

    def __init_ui(self, path: str, script: str) -> None:
        """
        Initializes the user interface.

        Args:
            path (str): Path of the file.
            script (str): Readable name of the script.
        """

        self.setWindowTitle(self.tr("Compare script changes"))
        self.resize(1100, 750)

        vlayout = QVBoxLayout()
        self.setLayout(vlayout)

        title_label = QLabel(
            self.tr("{0}\n{1}, {2}: changed by your reskin and by the update.").format(
                path, script, self.__conflict.name
            )
        )
        title_label.setTextFormat(Qt.TextFormat.PlainText)
        title_label.setWordWrap(True)
        vlayout.addWidget(title_label)

        splitter = QSplitter(Qt.Orientation.Vertical)
        vlayout.addWidget(splitter, 1)
        self.__tab_widget = self.__create_comparison()
        splitter.addWidget(self.__tab_widget)
        splitter.addWidget(self.__create_result())
        splitter.setSizes([400, 300])

        hlayout = QHBoxLayout()
        vlayout.addLayout(hlayout)
        hlayout.addStretch()
        self.__accept_button = QPushButton(self.tr("Use this result"))
        self.__accept_button.setProperty("primary", True)
        self.__accept_button.setDefault(True)
        hlayout.addWidget(self.__accept_button)
        self.__cancel_button = QPushButton(self.tr("Cancel"))
        hlayout.addWidget(self.__cancel_button)

    def __create_comparison(self) -> QTabWidget:
        """
        Returns:
            QTabWidget: Tabs that compare the three versions of the code.
        """

        old: str = self.tr("Old version")
        new: str = self.tr("New version")
        reskin: str = self.tr("Your reskin")
        conflict: ScriptConflict = self.__conflict

        tab_widget = QTabWidget()
        for title, titles, texts in (
            (
                self.tr("What you changed"),
                (old, reskin),
                (conflict.base, conflict.reskin),
            ),
            (
                self.tr("What the update changed"),
                (old, new),
                (conflict.base, conflict.update),
            ),
            (
                self.tr("Yours and the update"),
                (reskin, new),
                (conflict.reskin, conflict.update),
            ),
        ):
            view = TextDiffView()
            view.set_syntax_highlighter(ActionScriptHighlighter)
            view.set_titles(*titles)
            view.set_texts(*texts)
            tab_widget.addTab(view, title)

        return tab_widget

    def __create_result(self) -> QWidget:
        """
        Returns:
            QWidget: The editor for the result with the buttons that fill it.
        """

        widget = QWidget()
        vlayout = QVBoxLayout()
        vlayout.setContentsMargins(0, 0, 0, 0)
        widget.setLayout(vlayout)

        hlayout = QHBoxLayout()
        vlayout.addLayout(hlayout)
        result_label = QLabel(self.tr("Result (can be edited)"))
        result_label.setProperty("emphasized", True)
        hlayout.addWidget(result_label)
        hlayout.addStretch()
        self.__update_button = QPushButton(self.tr("Take the update"))
        hlayout.addWidget(self.__update_button)
        self.__reskin_button = QPushButton(self.tr("Keep mine"))
        hlayout.addWidget(self.__reskin_button)

        self.__result_edit = LineNumberTextEdit()
        self.__result_highlighter = ActionScriptHighlighter(
            self.__result_edit.document()
        )
        vlayout.addWidget(self.__result_edit, 1)

        self.__hint_label = QLabel()
        self.__hint_label.setTextFormat(Qt.TextFormat.PlainText)
        self.__hint_label.setWordWrap(True)
        vlayout.addWidget(self.__hint_label)

        return widget

    def __show_changes(self) -> None:
        """
        Scrolls the visible comparison and the result to the first change.
        """

        edits: list[LineNumberTextEdit] = self.__tab_widget.currentWidget().findChildren(
            LineNumberTextEdit
        )
        texts: list[list[str]] = [edit.toPlainText().splitlines() for edit in edits]
        first_change: int = sum(
            1 for _ in takewhile(lambda lines: len(set(lines)) == 1, zip(*texts))
        )
        for edit in (*edits, self.__result_edit):
            block = edit.document().findBlockByNumber(
                min(first_change, edit.blockCount() - 1)
            )
            edit.setTextCursor(QTextCursor(block))
            edit.centerCursor()

    @override
    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)

        # The editors get their final size after the dialog is shown.
        QTimer.singleShot(0, self.__show_changes)

    def __update_hint(self) -> None:
        """
        Tells what the current result means.
        """

        text: str = self.tr("Your own version of both changes.")
        if self.code == self.__conflict.update:
            text = self.tr("Your change in this function is lost.")
        elif self.code == self.__conflict.reskin:
            text = self.tr(
                "What the update changed in this function is missing; the menu may not "
                "work as intended."
            )
        elif not self.code.strip():
            text = self.tr("Nothing here: the function is removed.")
        self.__hint_label.setStyleSheet("")
        self.__hint_label.setText(text)

    @override
    def accept(self) -> None:
        try:
            ScriptChoiceChecker.check(self.__conflict, self.code)
        except ValueError as error:
            self.__hint_label.setStyleSheet(f"color: {ScriptConflictDialog.ERROR_COLOR}")
            self.__hint_label.setText(str(error))
            return

        super().accept()
