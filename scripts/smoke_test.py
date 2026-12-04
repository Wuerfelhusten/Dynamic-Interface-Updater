"""
Copyright (c) Modding Forge

Checks that a built DIU works: creates an update package from two tiny mods and applies
it, which runs the bundled Java runtime and FFDec's library. Usage:

    python scripts/smoke_test.py dist/DIU/DIU.exe
"""

import logging
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

log: logging.Logger = logging.getLogger("SmokeTest")

SWF_FILE: Path = Path("interface") / "smoke.swf"
"""Path of the SWF inside the test mods."""

OLD_COLOR: bytes = bytes((0x10, 0x20, 0x30))
"""Background color of the old version."""

NEW_COLOR: bytes = bytes((0x22, 0xE0, 0xA1))
"""Background color of the new version."""

TIMEOUT: int = 300
"""Seconds a command may take."""


def create_swf(background: bytes) -> bytes:
    """
    Creates an uncompressed SWF with a background color and one empty frame.

    Args:
        background (bytes): Background color as RGB.

    Returns:
        bytes: Contents of the SWF file.
    """

    # 550 x 400 px stage, 24 fps, 1 frame.
    body: bytes = bytes.fromhex("7800055f00000fa000") + bytes((0, 24)) + bytes((1, 0))
    # SetBackgroundColor (9), ShowFrame (1) and End (0) with short tag headers.
    body += struct.pack("<H", 9 << 6 | 3) + background
    body += struct.pack("<H", 1 << 6) + struct.pack("<H", 0)

    return b"FWS" + bytes((10,)) + struct.pack("<I", 8 + len(body)) + body


def create_mod(folder: Path, background: bytes) -> Path:
    """
    Creates a mod folder with one SWF.

    Args:
        folder (Path): Folder of the mod.
        background (bytes): Background color of the SWF as RGB.

    Returns:
        Path: The mod folder.
    """

    swf_path: Path = folder / SWF_FILE
    swf_path.parent.mkdir(parents=True)
    swf_path.write_bytes(create_swf(background))

    return folder


def run(command: list[str]) -> None:
    """
    Runs a command of DIU.

    Args:
        command (list[str]): The command line.

    Raises:
        RuntimeError: When the command fails.
    """

    log.info(f"Running '{' '.join(command)}'...")
    result = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT)
    if result.returncode != 0:
        raise RuntimeError(
            f"Exit code {result.returncode}.\n{result.stdout}\n{result.stderr}"
        )


def main() -> int:
    """
    Runs the smoke test against the executable given as first argument.

    Returns:
        int: The exit code.
    """

    logging.basicConfig(level=logging.INFO)
    executable: list[str] = sys.argv[1:]
    if not executable:
        log.error("No DIU executable given.")
        return 2

    # Windows does not find relative paths with forward slashes.
    if Path(executable[0]).is_file():
        executable[0] = str(Path(executable[0]).resolve())

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        old_mod: Path = create_mod(root / "old", OLD_COLOR)
        new_mod: Path = create_mod(root / "new", NEW_COLOR)
        package: Path = root / "package.zip"
        output: Path = root / "output"

        run(
            [
                *executable,
                "create-update",
                "--old",
                f"{old_mod}@1.0.0",
                "--new",
                f"{new_mod}@1.1.0",
                "--name",
                "Smoke",
                "-o",
                str(package),
            ]
        )
        run([*executable, "apply-update", str(package), str(old_mod), "-o", str(output)])

        updated: Path = output / SWF_FILE
        if not updated.is_file() or NEW_COLOR not in updated.read_bytes():
            log.error(f"'{updated}' does not have the new version's background.")
            return 1

    log.info("Smoke test passed.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
