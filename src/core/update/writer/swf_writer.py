"""
Copyright (c) Modding Forge
"""

import logging
from collections.abc import Callable

from core.swf.character_mapping import CharacterMapping
from core.swf.swf_document import SwfDocument
from core.update.element.diff_context import DiffContext
from core.update.element.element_change import ElementChange
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind
from core.update.element.swf_diff import SwfDiff
from core.update.merge.merge_decision import MergeDecision

from .character_copier import CharacterCopier
from .definition_writer import DefinitionWriter
from .document_writer import DocumentWriter
from .frame_writer import FrameWriter
from .slot_writer import SlotWriter
from .write_failure import WriteFailure


class SwfWriter:
    """
    Writes merged decisions into a reskin: definitions first (copying new characters
    when needed), then frames, slots and file properties; new exports and class scripts
    are inserted last. Tags without decisions keep their bytes.

    The writer is symmetric: updating a reskin starts from the new version, so there the
    reskin takes the place of the update here and the new version that of the reskin.
    """

    DEFINITION_KINDS: frozenset[ElementKind] = frozenset(
        {
            ElementKind.Character,
            ElementKind.Text,
            ElementKind.Attachment,
            ElementKind.ClassScript,
        }
    )
    """Element kinds written by the `DefinitionWriter`."""

    FRAME_KINDS: frozenset[ElementKind] = frozenset(
        {ElementKind.FrameCount, ElementKind.FrameLabel, ElementKind.FrameScript}
    )
    """Element kinds written by the `FrameWriter`."""

    DOCUMENT_KINDS: frozenset[ElementKind] = frozenset(
        {ElementKind.Export, ElementKind.Import, ElementKind.Header}
    )
    """Element kinds written by the `DocumentWriter`."""

    log: logging.Logger = logging.getLogger("SwfWriter")

    __update: SwfDocument
    __reskin: SwfDocument
    __update_mapping: CharacterMapping
    __copier: CharacterCopier

    def __init__(
        self,
        update: SwfDocument,
        reskin: SwfDocument,
        update_mapping: CharacterMapping,
        reskin_mapping: CharacterMapping,
        existing: dict[int, int],
    ) -> None:
        """
        Args:
            update (SwfDocument): New version of the file.
            reskin (SwfDocument): The reskin; changed in place.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            reskin_mapping (CharacterMapping): Old version mapped to the reskin.
            existing (dict[int, int]):
                Characters only in the new version that the reskin already has.
        """

        self.__update = update
        self.__reskin = reskin
        self.__update_mapping = update_mapping
        self.__copier = CharacterCopier(
            update, reskin, update_mapping, reskin_mapping, existing
        )

    @property
    def copied(self) -> dict[int, int]:
        """
        Characters only in the new version mapped to their copies in the reskin, those
        the reskin already had included.
        """

        return self.__copier.copied

    @property
    def missing_ids(self) -> set[int]:
        """Ids given to characters that are used but exist in neither file."""

        return self.__copier.missing_ids

    @property
    def copied_references(self) -> dict[str, str]:
        """
        References to characters that only exist in the new version mapped to the
        references of their copies in the reskin, for comparing both after writing.
        """

        return {
            f"{DiffContext.NEW_PREFIX}{update_id}": f"{DiffContext.NEW_PREFIX}{reskin_id}"
            for update_id, reskin_id in self.__copier.copied.items()
        }

    def write(
        self,
        decisions: list[MergeDecision],
        update_diff: SwfDiff,
        reskin_diff: SwfDiff,
    ) -> list[WriteFailure]:
        """
        Writes the decisions that apply the update.

        Args:
            decisions (list[MergeDecision]): All decisions of the file.
            update_diff (SwfDiff): Changes from the old to the new version.
            reskin_diff (SwfDiff): Changes from the old version to the reskin.

        Returns:
            list[WriteFailure]: Decisions that could not be written.
        """

        writing: list[MergeDecision] = [
            decision for decision in decisions if decision.writes
        ]
        failures: list[WriteFailure] = []

        definition_writer = DefinitionWriter(
            self.__update, self.__reskin, self.__copier, self.__update_mapping
        )
        document_writer = DocumentWriter(self.__update, self.__reskin, self.__copier)
        for decision in writing:
            if decision.key.kind in SwfWriter.DEFINITION_KINDS:
                failures.extend(self.__isolate(decision, definition_writer.write))

        failures.extend(
            FrameWriter(
                self.__update, self.__reskin, self.__copier, self.__update_mapping
            ).write([d for d in writing if d.key.kind in SwfWriter.FRAME_KINDS])
        )

        update_changes: dict[ElementKey, ElementChange] = {
            change.key: change for change in update_diff.changes
        }
        reskin_changes: dict[ElementKey, ElementChange] = {
            change.key: change for change in reskin_diff.changes
        }
        failures.extend(
            SlotWriter(
                self.__update, self.__reskin, self.__copier, self.__update_mapping
            ).write(
                [d for d in writing if d.key.kind == ElementKind.Slot],
                update_changes,
                reskin_changes,
            )
        )

        for decision in writing:
            if decision.key.kind in SwfWriter.DOCUMENT_KINDS:
                failures.extend(self.__isolate(decision, document_writer.write))

        self.__copier.finish()
        failures.extend(definition_writer.remove_unused())
        self.__reskin.swf.updateCharacters()
        self.__reskin.swf.resetTimelines(self.__reskin.swf)

        self.log.info(
            f"Wrote {len(writing) - len(failures)} of {len(writing)} change(s); "
            f"copied {len(self.__copier.copied)} character(s)."
        )

        return failures

    def __isolate(
        self, decision: MergeDecision, writer: Callable[[MergeDecision], None]
    ) -> list[WriteFailure]:
        """
        Writes a decision, recording a failure instead of stopping the whole file.

        Args:
            decision (MergeDecision): The decision.
            writer (Callable[[MergeDecision], None]): Function that writes the decision.

        Returns:
            list[WriteFailure]: The failure, if any.
        """

        try:
            writer(decision)
        # Isolation boundary: one element that can not be written must not stop the
        # others; the failure is reported instead.
        except Exception as error:
            self.log.warning(
                f"Failed to write '{decision.label}': {error}", exc_info=True
            )
            return [WriteFailure(decision=decision, reason=str(error))]

        return []
