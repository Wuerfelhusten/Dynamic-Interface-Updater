"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel

from .change_kind import ChangeKind
from .element_key import ElementKey
from .field_change import FieldChange


class ElementChange(BaseModel, frozen=True):
    """
    Change of an element between a source and a target file.
    """

    key: ElementKey
    """Address of the element."""

    kind: ChangeKind
    """Kind of the change."""

    label: str
    """Readable name of the element for reports, for example `menu.panel frame 1`."""

    fields: dict[str, FieldChange]
    """Changed fields with their values; all fields of added and removed elements."""
