"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from core.swf.character_mapping import CharacterMapping
from core.update.element.element_change import ElementChange

from .script_diff import ScriptDiff


class UpdateFileSource(BaseModel, frozen=True):
    """
    Old version of an SWF file in an update package, with the changes that lead from it
    to the new version.
    """

    version: str
    """Version of the mod the file belongs to."""

    path: Optional[str] = None
    """Path of the file in this version, if the new version moved it."""

    sha256: str
    """SHA-256 hash of the file, as hex."""

    package_path: str
    """Path of the file in the package."""

    identical: bool
    """Whether the file equals the new version byte by byte."""

    mapping: Optional[CharacterMapping] = None
    """Characters of this version mapped to the new version, if both differ."""

    changes: list[ElementChange] = []
    """Changes from this version to the new version."""

    scripts: list[ScriptDiff] = []
    """Decompiled versions of the changed scripts."""
