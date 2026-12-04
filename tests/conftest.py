"""
Copyright (c) Modding Forge
"""

import pytest

from core.java.java_runtime import JavaRuntime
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
