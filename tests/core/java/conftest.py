"""
Copyright (c) Modding Forge
"""

from pathlib import Path

import pytest

from core.java.java_runtime import JavaRuntime
from core.java.legacy_ffdec import LegacyFFDec
from java_test_utils import JavaTestUtils


@pytest.fixture(scope="session")
def java_runtime() -> JavaRuntime:
    """
    Provides the running virtual machine for all tests of a session; it cannot be
    restarted after a shutdown.

    Returns:
        JavaRuntime: The running virtual machine.
    """

    runtime: JavaRuntime = JavaRuntime.get_optional() or JavaRuntime(
        JavaTestUtils.RES_PATH
    )
    if not runtime.jvm_path.is_file():
        pytest.skip("Java runtime not built; run 'scripts/build_runtime.py'.")

    runtime.start()

    return runtime


@pytest.fixture
def legacy_ffdec(java_runtime: JavaRuntime) -> LegacyFFDec:
    """
    Provides the legacy FFDec library.

    Args:
        java_runtime (JavaRuntime): The running virtual machine.

    Returns:
        LegacyFFDec: The legacy FFDec library.
    """

    return LegacyFFDec(java_runtime, JavaTestUtils.RES_PATH)


@pytest.fixture
def legacy_swf_file(java_runtime: JavaRuntime, tmp_path: Path) -> Path:
    """
    Provides an SWF file with one empty shape, written by the legacy FFDec library.

    Args:
        java_runtime (JavaRuntime): The running virtual machine.
        tmp_path (Path): Temporary folder of the test.

    Returns:
        Path: The SWF file.
    """

    swf_file: Path = tmp_path / "test.swf"
    JavaTestUtils.create_legacy_swf(java_runtime, swf_file)

    return swf_file
