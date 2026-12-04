"""
Copyright (c) Modding Forge
"""

import logging

from core.swf.character_mapping import CharacterMapping
from core.swf.swf_document import SwfDocument

from .character_differ import CharacterDiffer
from .diff_context import DiffContext
from .document_differ import DocumentDiffer
from .element_change import ElementChange
from .element_kind import ElementKind
from .swf_diff import SwfDiff
from .timeline_differ import TimelineDiffer


class ElementDiffer:
    """
    Compares two SWF files element by element, based on the mapping of their
    characters.
    """

    log: logging.Logger = logging.getLogger("ElementDiffer")

    __context: DiffContext

    def __init__(
        self, source: SwfDocument, target: SwfDocument, mapping: CharacterMapping
    ) -> None:
        """
        Args:
            source (SwfDocument): File the changes start from.
            target (SwfDocument): File the changes lead to.
            mapping (CharacterMapping): Characters of the source mapped to the target.
        """

        self.__context = DiffContext(source, target, mapping)

    def diff(self) -> SwfDiff:
        """
        Compares both files.

        Returns:
            SwfDiff: The changes, ordered by element kind and address.
        """

        changes: list[ElementChange] = (
            CharacterDiffer(self.__context).diff()
            + TimelineDiffer(self.__context).diff()
            + DocumentDiffer(self.__context).diff()
        )
        kinds: list[ElementKind] = list(ElementKind)
        changes.sort(
            key=lambda change: (
                kinds.index(change.key.kind),
                change.key.character_id,
                change.key.frame or 0,
                change.key.depth or 0,
                change.key.name or "",
            )
        )

        diff = SwfDiff(changes=changes)
        self.log.debug(f"Found {len(changes)} change(s): {diff.count_by_kind()}.")

        return diff
