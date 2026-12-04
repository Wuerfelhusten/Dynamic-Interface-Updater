"""
Copyright (c) Modding Forge
"""

from pathlib import Path

import pytest

from core.java.java_runtime import JavaRuntime


RES_PATH: Path = Path(__file__).parents[1] / "res"
"""Resources folder of the project."""


@pytest.fixture(scope="session")
def java_runtime() -> JavaRuntime:
    """
    Provides the running virtual machine for all tests of a session; it cannot be
    restarted after a shutdown.

    Returns:
        JavaRuntime: The running virtual machine.
    """

    runtime: JavaRuntime = JavaRuntime.get_optional() or JavaRuntime(RES_PATH)
    if not runtime.jvm_path.is_file():
        pytest.skip("Java runtime not built; run 'scripts/build_runtime.py'.")

    runtime.start()

    return runtime
