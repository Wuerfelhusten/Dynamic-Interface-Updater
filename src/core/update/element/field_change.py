"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel


class FieldChange(BaseModel, frozen=True):
    """
    Values of a field of an element in the source and the target file. References to
    characters are written as source ids; characters that only exist in the target are
    written as `new:<target id>`.
    """

    before: Optional[str]
    """Value in the source file, None if the element does not exist there."""

    after: Optional[str]
    """Value in the target file, None if the element does not exist there."""
