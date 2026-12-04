"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel


class ModVersion(BaseModel, frozen=True):
    """
    SWF files of a version of a mod.
    """

    version: str
    """Version of the mod, for example `0.9.6`."""

    files: dict[str, bytes]
    """
    Paths of the SWF files relative to the mod's data folder (with `/`, for example
    `interface/racesex_menu.swf`) mapped to their contents.
    """
