"""
Copyright (c) Cutleast
"""

from pathlib import Path
from typing import override

from cutleast_core_lib.core.utilities.logger import Logger
from cutleast_core_lib.ui.widgets.about_dialog import AboutDialog
from cutleast_core_lib.ui.widgets.extended_main_window import ExtendedMainWindow
from PySide6.QtGui import QCloseEvent, QShowEvent
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QApplication, QMessageBox

from core.config.config import Config
from core.utilities.credits import Credits
from core.utilities.licenses import LICENSES

from .main_widget import MainWidget
from .menubar import MenuBar


class MainWindow(ExtendedMainWindow):
    """
    Main window of DIU; the menu bar sits in the native title bar.
    """

    INITIAL_WIDTH: int = 1000
    """Width of the window when it is first shown."""

    INITIAL_CONTENT_HEIGHT: int = 600
    """Height of the window below the title bar when it is first shown."""

    __initial_size_applied: bool

    __menu_bar: MenuBar
    __main_widget: MainWidget
    __composition_widget: QOpenGLWidget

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

        self.__initial_size_applied = False

        self.__init_ui(logger, config, tool_version, data_path)

        self.__menu_bar.exit_signal.connect(self.close)
        self.__menu_bar.about_signal.connect(self.__show_about)
        self.__menu_bar.about_qt_signal.connect(self.__show_about_qt)

    def __init_ui(
        self, logger: Logger, config: Config, tool_version: str, data_path: Path
    ) -> None:
        self.__init_menu_bar()
        self.__init_main_widget(logger, config, tool_version, data_path)
        self.__init_composition_widget()

    def __init_menu_bar(self) -> None:
        self.__menu_bar = MenuBar()
        self.setMenuBar(self.__menu_bar)

    def __init_main_widget(
        self, logger: Logger, config: Config, tool_version: str, data_path: Path
    ) -> None:
        self.__main_widget = MainWidget(logger, config, tool_version, data_path)
        self.setCentralWidget(self.__main_widget)

    def __init_composition_widget(self) -> None:
        """
        Adds a hidden OpenGL widget so the window uses OpenGL composition from the
        start. Otherwise Qt recreates the native window, which hides it briefly, when
        the first OpenGL widget of the application appears, like the transition
        overlay of the core library's tab widget in the about dialog.
        """

        self.__composition_widget = QOpenGLWidget(self)
        self.__composition_widget.setGeometry(0, 0, 1, 1)
        self.__composition_widget.hide()

    @override
    def showEvent(self, event: QShowEvent) -> None:
        """
        Applies the initial window size when the window is first shown. The native
        title bar creates the window with Qt's default size, which replaces any size
        set before; it also lies inside the window, so its height is added.

        Args:
            event (QShowEvent): The show event.
        """

        if not self.__initial_size_applied:
            self.__initial_size_applied = True
            self.resize(
                MainWindow.INITIAL_WIDTH,
                MainWindow.INITIAL_CONTENT_HEIGHT + self.titleBar().height(),
            )

        super().showEvent(event)

    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()

        if self.__main_widget.close():
            QApplication.quit()

    def __show_about(self) -> None:
        AboutDialog(
            app_license="GNU General Public License v3.0",
            licenses=LICENSES,
            text=self.tr(
                "Created by {0} ({1})<br>Based on <a href='{2}'>{3}</a><br>by {4} ({5})"
                "<br><br>Licensed under GNU General Public License v3.0"
            ).format(
                Credits.AUTHOR,
                MainWindow.__format_links(Credits.AUTHOR_LINKS),
                Credits.BASE_URL,
                Credits.BASE_NAME,
                Credits.BASE_AUTHOR,
                MainWindow.__format_links(Credits.BASE_AUTHOR_LINKS),
            ),
            parent=self,
        ).exec()

    @staticmethod
    def __format_links(links: list[tuple[str, str]]) -> str:
        """
        Args:
            links (list[tuple[str, str]]): Names and URLs.

        Returns:
            str: The links as rich text, separated like the core library's credits.
        """

        return " | ".join(f"<a href='{url}'>{name}</a>" for name, url in links)

    def __show_about_qt(self) -> None:
        QMessageBox.aboutQt(self, self.tr("About Qt"))
