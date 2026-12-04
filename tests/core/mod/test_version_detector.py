"""
Copyright (c) Modding Forge
"""

from typing import Optional

import pytest

from core.mod.version_detector import VersionDetector


class TestVersionDetector:
    """
    Tests `core.mod.version_detector.VersionDetector`.
    """

    @pytest.mark.parametrize(
        "name, expected",
        [
            ("OpenRaceMenu-0.9.6-beta", "0.9.6-beta"),
            ("OpenRaceMenu 1.2.3", "1.2.3"),
            (
                "RaceMenu Anniversary Edition v0-4-20-0-19080-0-4-20-0-1776620918",
                "0.4.20.0",
            ),
            ("Dear Diary - RaceMenu Patch-97355-v1-1-1757966154", "1.1"),
            ("My Reskin", None),
        ],
    )
    def test_detect(self, name: str, expected: Optional[str]) -> None:
        """
        Tests that versions are read from names of mod pages and mod managers.
        """

        # when
        version: Optional[str] = VersionDetector.detect(name)

        # then
        assert version == expected

    @pytest.mark.parametrize(
        "name, expected",
        [
            ("OpenRaceMenu-0.9.6-beta", "OpenRaceMenu"),
            (
                "RaceMenu Anniversary Edition v0-4-20-0-19080",
                "RaceMenu Anniversary Edition",
            ),
            ("My Reskin", "My Reskin"),
        ],
    )
    def test_get_mod_name(self, name: str, expected: str) -> None:
        """
        Tests that the mod's name is the text before the version.
        """

        # when
        mod_name: str = VersionDetector.get_mod_name(name)

        # then
        assert mod_name == expected
