"""
Copyright (c) Modding Forge
"""

from collections import defaultdict
from typing import Optional

import jpype

from core.swf.character_mapping import CharacterMapping
from core.swf.swf_document import SwfDocument
from core.update.element.element_kind import ElementKind
from core.update.merge.merge_decision import MergeDecision

from .character_copier import CharacterCopier
from .timeline_editor import TimelineEditor
from .write_failure import WriteFailure


class FrameWriter:
    """
    Writes merged decisions about frames into the timelines of the reskin: frame
    counts, frame labels and frame scripts.
    """

    LABEL_TAG: str = "FrameLabel"
    """Name of the tag that labels a frame."""

    SCRIPT_TAG: str = "DoAction"
    """Name of the tag that holds a frame script."""

    __update: SwfDocument
    __reskin: SwfDocument
    __copier: CharacterCopier
    __update_mapping: CharacterMapping

    def __init__(
        self,
        update: SwfDocument,
        reskin: SwfDocument,
        copier: CharacterCopier,
        update_mapping: CharacterMapping,
    ) -> None:
        """
        Args:
            update (SwfDocument): New version of the file.
            reskin (SwfDocument): The reskin being written.
            copier (CharacterCopier): Resolves characters of the new version.
            update_mapping (CharacterMapping): Old version mapped to the new version.
        """

        self.__update = update
        self.__reskin = reskin
        self.__copier = copier
        self.__update_mapping = update_mapping

    def write(self, decisions: list[MergeDecision]) -> list[WriteFailure]:
        """
        Writes frame decisions that apply the update; frame counts first, so that
        later decisions find their frames.

        Args:
            decisions (list[MergeDecision]): Frame decisions that write.

        Returns:
            list[WriteFailure]: Decisions that could not be written.
        """

        by_timeline: dict[int, list[MergeDecision]] = defaultdict(list)
        for decision in decisions:
            by_timeline[decision.key.character_id].append(decision)

        failures: list[WriteFailure] = []
        for base_timeline_id, timeline_decisions in sorted(by_timeline.items()):
            reskin_id: Optional[int] = self.__copier.get_reskin_id(base_timeline_id)
            update_id: Optional[int] = (
                SwfDocument.ROOT_ID
                if base_timeline_id == SwfDocument.ROOT_ID
                else self.__update_mapping.get_target(base_timeline_id)
            )
            if reskin_id is None or update_id is None:
                failures.extend(
                    WriteFailure(decision=decision, reason="Timeline missing.")
                    for decision in timeline_decisions
                )
                continue

            editor: TimelineEditor = self.__get_editor(self.__reskin, reskin_id)
            update_editor: TimelineEditor = self.__get_editor(self.__update, update_id)
            ordered: list[MergeDecision] = sorted(
                timeline_decisions,
                key=lambda decision: decision.key.kind != ElementKind.FrameCount,
            )
            for decision in ordered:
                self.__write_decision(editor, update_editor, decision)

            editor.finish()

        return failures

    def __write_decision(
        self,
        editor: TimelineEditor,
        update_editor: TimelineEditor,
        decision: MergeDecision,
    ) -> None:
        """
        Writes a frame decision.

        Args:
            editor (TimelineEditor): Editor of the reskin's timeline.
            update_editor (TimelineEditor): Editor of the new version's timeline (read).
            decision (MergeDecision): The decision.
        """

        if decision.key.kind == ElementKind.FrameCount:
            editor.set_frame_count(int(decision.update or "0"))
            return

        frame: int = decision.key.frame or 1
        tag_name: str = (
            FrameWriter.LABEL_TAG
            if decision.key.kind == ElementKind.FrameLabel
            else FrameWriter.SCRIPT_TAG
        )
        reskin_tags: list[jpype.JObject] = [
            tag
            for tag in editor.get_frame_tags(frame)
            if str(tag.getTagName()) == tag_name
        ]
        if decision.script is not None:
            # Only scripts of frames with a single script are merged.
            reskin_tags[0].setActionBytes(decision.script)
            reskin_tags[0].setModified(True)
            return

        for tag in reskin_tags:
            editor.remove(tag)

        update_tags: list[jpype.JObject] = [
            tag
            for tag in update_editor.get_frame_tags(frame)
            if str(tag.getTagName()) == tag_name
        ]
        for tag in update_tags:
            copied: jpype.JObject = tag.cloneTag()
            copied.setSwf(self.__reskin.swf, True)
            copied.setModified(True)
            if tag_name == FrameWriter.LABEL_TAG:
                editor.insert_at_frame_start(frame, copied)
            else:
                editor.insert_at_frame_end(frame, copied)

    def __get_editor(self, document: SwfDocument, timeline_id: int) -> TimelineEditor:
        """
        Args:
            document (SwfDocument): The reskin or the new version.
            timeline_id (int): Id of a timeline of the file.

        Returns:
            TimelineEditor: Editor of the timeline.
        """

        swf: jpype.JObject = document.swf
        if timeline_id == SwfDocument.ROOT_ID:
            return TimelineEditor(swf, swf, True)

        tag: jpype.JObject = (
            self.__copier.get_reskin_tag(timeline_id)
            if document is self.__reskin
            else document.get_tag(timeline_id)
        )

        return TimelineEditor(tag, swf, False)
