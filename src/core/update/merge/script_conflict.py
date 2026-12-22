"""
Copyright (c) Modding Forge
"""

import hashlib
from typing import Optional

from pydantic import BaseModel


class ScriptConflict(BaseModel, frozen=True):
    """
    Function or variable of a script that the update and the reskin changed in ways that
    do not fit together.
    """

    name: str
    """Name of the function or variable."""

    base: str
    """Code in the old version, empty if missing."""

    update: str
    """Code in the new version, empty if missing."""

    reskin: str
    """Code in the reskin, empty if missing."""

    choice: Optional[str] = None
    """Code the user decided for, None if undecided."""

    @property
    def key(self) -> str:
        """
        Identifies the question: the same three versions of the code get the same key, in
        every run and every package.
        """

        return hashlib.sha256(
            "\0".join((self.name, self.base, self.update, self.reskin)).encode("utf-8")
        ).hexdigest()
