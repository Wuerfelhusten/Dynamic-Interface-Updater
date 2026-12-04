"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel


class RestyleItem(BaseModel, frozen=True):
    """
    Visible part the update added to the reskin with the look of the update, which the
    reskinner may want to restyle.
    """

    label: str
    """Readable name of the part, as in the new version."""

    type: str
    """Type of the part, for example `DefineShape3`."""
