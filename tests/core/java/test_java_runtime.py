"""
Copyright (c) Modding Forge
"""

from core.java.java_runtime import JavaRuntime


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
