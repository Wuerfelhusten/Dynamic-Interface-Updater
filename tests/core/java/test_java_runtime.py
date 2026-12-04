"""
Copyright (c) Modding Forge
"""

import jpype

from core.java.java_runtime import JavaRuntime
from java_test_utils import JavaTestUtils


class TestJavaRuntime:
    """
    Tests `core.java.java_runtime.JavaRuntime`.
    """

    def test_start_twice(self, java_runtime: JavaRuntime) -> None:
        """
        Tests that starting the running virtual machine again keeps it running.
        """

        # when
        java_runtime.start()

        # then
        assert JavaRuntime.is_running()

    def test_class_path_contains_ffdec_library(self, java_runtime: JavaRuntime) -> None:
        """
        Tests that the class path contains the current FFDec library.
        """

        # when
        class_path_names: list[str] = [path.name for path in java_runtime.class_path]

        # then
        assert "ffdec_lib.jar" in class_path_names

    def test_create_class_loader_isolates_library(
        self, java_runtime: JavaRuntime
    ) -> None:
        """
        Tests that a class loader provides its own version of a library that is also on
        the class path.
        """

        # given
        exporter_name: str = "com.jpexs.decompiler.flash.exporters.swf.SwfXmlExporter"

        # when
        class_loader: jpype.JObject = java_runtime.create_class_loader(
            JavaTestUtils.get_legacy_jar_files()
        )
        legacy_exporter: jpype.JClass = jpype.JClass(exporter_name, loader=class_loader)
        current_exporter: jpype.JClass = jpype.JClass(exporter_name)

        # then
        assert legacy_exporter.class_.getClassLoader() == class_loader
        assert current_exporter.class_.getClassLoader() != class_loader
        # Only the current version declares the major version of its XML format.
        assert int(current_exporter.XML_EXPORT_VERSION_MAJOR) >= 4
        assert not hasattr(legacy_exporter, "XML_EXPORT_VERSION_MAJOR")
