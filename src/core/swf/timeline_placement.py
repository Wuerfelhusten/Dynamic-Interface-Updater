"""
Copyright (c) Modding Forge
"""

from typing import Optional

from pydantic import BaseModel


class TimelinePlacement(BaseModel, frozen=True):
    """
    Placement of a character on a timeline (the root timeline or a sprite's timeline).
    """

    frame: int
    """Frame of the placement, starting at 1."""

    depth: int
    """Depth the character is placed at."""

    character_id: int
    """Id of the placed character."""

    instance_name: Optional[str]
    """Instance name of the placed character, if any."""
