"""
Copyright (c) Modding Forge
"""

import logging
from pathlib import Path
from typing import cast, override

import jpype
import jpype.config
from cutleast_core_lib.core.utilities.singleton import Singleton


class JavaRuntime(Singleton):
    """
    Java virtual machine inside the application's process that hosts FFDec's library.
    It runs from the bundled runtime, independently of an installed Java, and is
    started at most once per session: a JVM cannot be restarted after a shutdown.
    """

    RUNTIME_FOLDER: str = "runtime"
    """Folder of the bundled Java runtime inside the resources folder."""

    LIBRARY_FOLDER: str = "ffdec_lib"
    """Folder of FFDec's library and its dependencies inside the resources folder."""

    JVM_OPTIONS: tuple[str, ...] = ("-Djava.awt.headless=true",)
    """Options of the virtual machine; FFDec never opens windows here."""

    log: logging.Logger = logging.getLogger("JavaRuntime")

    __res_path: Path

    @override
    def __init__(self, res_path: Path) -> None:
        """
        Args:
            res_path (Path): Resources folder of the application.
        """

        super().__init__()

        self.__res_path = res_path

    @property
    def jvm_path(self) -> Path:
        """Path to the virtual machine library of the bundled runtime."""

        return (
            self.__res_path / JavaRuntime.RUNTIME_FOLDER / "bin" / "server" / "jvm.dll"
        )

    @property
    def class_path(self) -> list[Path]:
        """Jar files of FFDec's library and its dependencies."""

        return sorted((self.__res_path / JavaRuntime.LIBRARY_FOLDER).glob("*.jar"))

    @staticmethod
    def is_running() -> bool:
        """
        Returns:
            bool: Whether the virtual machine is running.
        """

        return bool(jpype.isJVMStarted())

    def start(self) -> None:
        """
        Starts the virtual machine unless it is running already.

        Raises:
            FileNotFoundError: When the runtime or FFDec's library is missing.
        """

        if JavaRuntime.is_running():
            return

        if not self.jvm_path.is_file():
            raise FileNotFoundError(
                f"Java runtime not found at '{self.jvm_path}'. Build it with "
                "'scripts/build_runtime.py'."
            )

        class_path: list[Path] = self.class_path
        if not class_path:
            raise FileNotFoundError(
                "FFDec library not found in "
                f"'{self.__res_path / JavaRuntime.LIBRARY_FOLDER}'."
            )

        self.log.info(f"Starting Java virtual machine from '{self.jvm_path}'...")
        jpype.startJVM(
            str(self.jvm_path),
            *JavaRuntime.JVM_OPTIONS,
            classpath=[str(path) for path in class_path],
            convertStrings=False,
        )
        self.log.info(f"Java virtual machine {jpype.getJVMVersion()} started.")

    def create_class_loader(self, jar_files: list[Path]) -> jpype.JObject:
        """
        Creates a class loader for the specified jar files that is isolated from the
        class path, so that another version of a library on it can be used alongside.
        Starts the virtual machine if it is not running yet.

        Args:
            jar_files (list[Path]): Jar files of the library and its dependencies.

        Returns:
            jpype.JObject: The class loader (`java.net.URLClassLoader`).
        """

        self.start()

        url_class: jpype.JClass = jpype.JClass("java.net.URL")
        file_class: jpype.JClass = jpype.JClass("java.io.File")
        class_loader_class: jpype.JClass = jpype.JClass("java.lang.ClassLoader")
        url_class_loader_class: jpype.JClass = jpype.JClass("java.net.URLClassLoader")

        # `JArray(<class>)` creates an array class; JPype's annotations call it an array.
        url_array_class = cast(jpype.JClass, jpype.JArray(url_class))
        urls: jpype.JObject = url_array_class(
            [file_class(str(jar_file)).toURI().toURL() for jar_file in jar_files]
        )

        # The platform class loader as parent provides the Java runtime's classes but
        # not the class path, which holds the current version of FFDec's library.
        return url_class_loader_class(urls, class_loader_class.getPlatformClassLoader())

    def shutdown(self) -> None:
        """
        Shuts the virtual machine down. Only call this when the application exits;
        it cannot be started again afterwards.
        """

        if JavaRuntime.is_running():
            self.log.info("Shutting down Java virtual machine...")

            # Destroying the virtual machine waits for every thread attached to it,
            # including finished worker threads of the application, and never returns.
            # The process exit releases the virtual machine instead.
            jpype.config.destroy_jvm = False
            jpype.shutdownJVM()
