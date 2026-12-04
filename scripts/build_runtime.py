"""
Copyright (c) Modding Forge

Run this script from the project's root folder to build the minimal Java runtime in
`./res/runtime` that hosts FFDec's libraries. It requires a JDK (17 or newer) with
`jlink`, found through `JAVA_HOME` or the `PATH`.
"""

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

RUNTIME_MODULES: list[str] = [
    "java.base",
    "java.compiler",
    "java.desktop",
    "java.logging",
    "java.sql",
    "jdk.unsupported",
    "jdk.zipfs",
]
"""
Java modules of the runtime: the ones the current and the legacy FFDec library need
(determined with `jdeps`) and `jdk.zipfs`, which JPype needs to look into jar files.
"""

OUTPUT_FOLDER: Path = Path("res") / "runtime"
"""Folder the runtime is built into."""

log: logging.Logger = logging.getLogger("BuildRuntime")


def find_jlink() -> Path:
    """
    Finds the `jlink` executable of the installed JDK.

    Raises:
        FileNotFoundError: When no JDK with `jlink` is available.

    Returns:
        Path: Path to the `jlink` executable.
    """

    java_home: Optional[str] = os.environ.get("JAVA_HOME")
    if java_home is not None:
        candidate: Path = Path(java_home) / "bin" / "jlink.exe"
        if candidate.is_file():
            return candidate

    found: Optional[str] = shutil.which("jlink")
    if found is None:
        raise FileNotFoundError(
            "No JDK with jlink found. Install a JDK and set JAVA_HOME or add it to the "
            "PATH."
        )

    return Path(found)


def build_runtime(output_folder: Path) -> None:
    """
    Builds the minimal Java runtime, replacing an existing one.

    Args:
        output_folder (Path): Folder the runtime is built into.

    Raises:
        subprocess.CalledProcessError: When `jlink` fails.
    """

    jlink: Path = find_jlink()
    log.info(f"Building Java runtime with '{jlink}' into '{output_folder}'...")

    if output_folder.exists():
        shutil.rmtree(output_folder)

    subprocess.run(
        [
            str(jlink),
            "--add-modules",
            ",".join(RUNTIME_MODULES),
            "--strip-debug",
            "--no-header-files",
            "--no-man-pages",
            "--compress",
            "zip-6",
            "--output",
            str(output_folder),
        ],
        check=True,
    )

    log.info("Java runtime built.")


def main() -> None:
    """
    Builds the runtime into the default output folder.
    """

    logging.basicConfig(level=logging.INFO)
    build_runtime(OUTPUT_FOLDER)


if __name__ == "__main__":
    main()
