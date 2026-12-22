"""
Copyright (c) Modding Forge
"""

import re
from typing import Optional


class VersionDetector:
    """
    Reads mod versions from names of files and folders, as mod pages and mod managers
    name them.
    """

    PREFIXED_PATTERN: re.Pattern[str] = re.compile(
        r"(?:^|[\s_\-(\[])v(\d+(?:[.\-]\d+)*)", re.IGNORECASE
    )
    """
    Version after a `v`; mod managers write its dots as dashes and append ids, like
    `RaceMenu v0-4-20-0-19080-0-4-20-0-1776620918`.
    """

    PLAIN_PATTERN: re.Pattern[str] = re.compile(
        r"(?<![\d.])(\d+(?:\.\d+)+(?:-(?:alpha|beta|rc|pre)\.?\d*)?)", re.IGNORECASE
    )
    """Dotted version with an optional pre-release suffix, like `0.9.6-beta`."""

    PRE_RELEASE_PATTERN: re.Pattern[str] = re.compile(
        r"-([a-z]+)\.?(\d*)", re.IGNORECASE
    )
    """Pre-release suffix of a version, like `-rc4`."""

    MAX_PART_LENGTH: int = 3
    """Number parts longer than this are ids or timestamps, not version parts."""

    @staticmethod
    def detect(name: str) -> Optional[str]:
        """
        Reads the version from a name.

        Args:
            name (str): Name of a file or folder, for example `OpenRaceMenu-0.9.6-beta`.

        Returns:
            Optional[str]: The version, for example `0.9.6-beta`; None if the name has
                none.
        """

        plain: Optional[re.Match[str]] = VersionDetector.PLAIN_PATTERN.search(name)
        if plain is not None:
            return plain.group(1)

        prefixed: Optional[re.Match[str]] = VersionDetector.PREFIXED_PATTERN.search(name)
        if prefixed is None:
            return None

        parts: list[str] = []
        for part in re.split(r"[.\-]", prefixed.group(1)):
            if len(part) > VersionDetector.MAX_PART_LENGTH:
                break
            parts.append(part)

        return ".".join(parts) or None

    @staticmethod
    def get_sort_key(version: str) -> tuple[tuple[int, ...], bool, str, int]:
        """
        Args:
            version (str): A version, for example `1.0.0-rc4`.

        Returns:
            tuple[tuple[int, ...], bool, str, int]:
                Key that sorts versions by age, pre-releases before their release.
        """

        numbers: tuple[int, ...] = tuple(
            int(part) for part in re.findall(r"\d+", version.partition("-")[0])
        )
        suffix: Optional[re.Match[str]] = VersionDetector.PRE_RELEASE_PATTERN.search(
            version
        )
        if suffix is None:
            return numbers, True, "", 0

        return numbers, False, suffix.group(1).lower(), int(suffix.group(2) or 0)

    @staticmethod
    def get_mod_name(name: str) -> str:
        """
        Reads the mod's name from a name with a version, the text before the version.

        Args:
            name (str): Name of a file or folder, for example `OpenRaceMenu-0.9.6-beta`.

        Returns:
            str: The mod's name, for example `OpenRaceMenu`; the whole name if it has no
                version.
        """

        matches: list[re.Match[str]] = [
            match
            for match in (
                VersionDetector.PLAIN_PATTERN.search(name),
                VersionDetector.PREFIXED_PATTERN.search(name),
            )
            if match is not None
        ]
        if not matches:
            return name.strip()

        start: int = min(match.start() for match in matches)

        return name[:start].strip(" -_([v") or name.strip()
