"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from core.update.element.element_key import ElementKey


class ScriptDiff(BaseModel, frozen=True):
    """
    Decompiled old and new version of a changed script, stored in an update package.
    """

    key: ElementKey
    """Address of the script (class or frame script) in the old file."""

    label: str
    """Readable name of the script."""

    old_path: Optional[str]
    """Path of the decompiled old script in the package, None if it was added."""

    new_path: Optional[str]
    """Path of the decompiled new script in the package, None if it was removed."""

    diff_path: str
    """Path of the unified diff between both scripts in the package."""
