"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel

from .element_kind import ElementKind


class ElementKey(BaseModel, frozen=True):
    """
    Address of an element of an SWF file. Character ids refer to the source file of a
    comparison, so that the changes of two comparisons with the same source can be
    joined; only added characters are addressed by their id in the target file.
    """

    kind: ElementKind
    """Kind of the element."""

    character_id: int = 0
    """
    Character the element belongs to: the character itself, the timeline of a slot or
    frame, the sprite of a class script or 0 for the root timeline and the file.
    """

    frame: Optional[int] = None
    """Frame of a slot, frame label or frame script, starting at 1."""

    depth: Optional[int] = None
    """Depth of a slot."""

    name: Optional[str] = None
    """Name of an attachment tag, an export, an import or a header property."""
