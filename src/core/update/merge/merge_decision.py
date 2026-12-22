"""
Copyright (c) Modding Forge
"""

from typing import ClassVar, Optional

from pydantic import BaseModel

from core.update.element.change_kind import ChangeKind
from core.update.element.element_key import ElementKey

from .merge_outcome import MergeOutcome
from .script_conflict import ScriptConflict


class MergeDecision(BaseModel, frozen=True):
    """
    Decision about one field of an element (or a whole element) changed by the update.
    """

    WHOLE_ELEMENT: ClassVar[str] = "*"
    """Field name of decisions about adding or removing a whole element."""

    PRESENT: ClassVar[str] = "present"
    """Value of whole elements that exist."""

    key: ElementKey
    """Address of the element in the old version."""

    label: str
    """Readable name of the element."""

    field: str
    """Decided field, or `WHOLE_ELEMENT` for added and removed elements."""

    change: ChangeKind
    """Kind of the update's change of the element."""

    outcome: MergeOutcome
    """Outcome of the decision."""

    base: Optional[str]
    """Value in the old version, None if missing."""

    update: Optional[str]
    """Value in the new version, None if missing."""

    reskin: Optional[str]
    """Value in the reskin, None if missing."""

    conflict_id: Optional[str] = None
    """Id of the conflict, if update and reskin changed the field differently."""

    parts: list[str] = []
    """
    Parts of a structured value (like a matrix) taken from the update, when update and
    reskin changed different parts of it; empty if the whole value is taken.
    """

    script: Optional[bytes] = None
    """Bytecode of the script merged from the changes of update and reskin, if any."""

    script_conflicts: list[ScriptConflict] = []
    """
    Functions and variables of a merged script that both changed differently, decided by
    the user or not.
    """

    @property
    def writes(self) -> bool:
        """Whether the decision changes the reskin."""

        return self.outcome.writes or self.script is not None

    @property
    def subject(self) -> str:
        """Readable name of what was decided: the field or the parts of a script."""

        return (
            ", ".join(
                conflict.name
                for conflict in self.script_conflicts
                if conflict.choice is None
            )
            or self.field
        )
