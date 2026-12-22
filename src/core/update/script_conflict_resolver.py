"""
Copyright (c) Modding Forge
"""

import logging
from typing import Optional

import jpype

from core.swf.character_mapping import CharacterMapping
from core.swf.script_compiler import ScriptCompiler
from core.swf.swf_document import SwfDocument

from .element.change_kind import ChangeKind
from .merge.conflict_choice import ConflictChoice
from .merge.merge_decision import MergeDecision
from .merge.merge_outcome import MergeOutcome
from .merge.script_merge import ScriptMerge
from .merge.script_merger import ScriptMerger
from .merge.script_version import ScriptVersion
from .script_extractor import ScriptExtractor


class ScriptConflictResolver:
    """
    Merges scripts that both the update and the reskin changed, instead of replacing
    one side's whole script. Scripts FFDec can not compile stay conflicts.
    """

    log: logging.Logger = logging.getLogger("ScriptConflictResolver")

    __choices: dict[str, str]
    __base: SwfDocument
    __update: SwfDocument
    __reskin: SwfDocument
    __update_scripts: ScriptExtractor
    __reskin_scripts: ScriptExtractor

    def __init__(
        self,
        base: SwfDocument,
        update: SwfDocument,
        reskin: SwfDocument,
        update_mapping: CharacterMapping,
        reskin_mapping: CharacterMapping,
        choices: dict[str, str],
    ) -> None:
        """
        Args:
            base (SwfDocument): Old version the reskin is based on.
            update (SwfDocument): New version of the file.
            reskin (SwfDocument): The reskin, not yet written.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            reskin_mapping (CharacterMapping): Old version mapped to the reskin.
            choices (dict[str, str]):
                Keys of conflicts mapped to the code the user decided for.
        """

        self.__choices = choices
        self.__base = base
        self.__update = update
        self.__reskin = reskin
        self.__update_scripts = ScriptExtractor(base, update, update_mapping)
        self.__reskin_scripts = ScriptExtractor(base, reskin, reskin_mapping)

    def resolve(self, decisions: list[MergeDecision]) -> list[MergeDecision]:
        """
        Merges the conflicting scripts among the decisions of a file.

        Args:
            decisions (list[MergeDecision]): The decisions.

        Returns:
            list[MergeDecision]: The decisions, with merged scripts where possible.
        """

        resolved: list[MergeDecision] = []
        for decision in decisions:
            if (
                decision.key.kind in ScriptExtractor.SCRIPT_KINDS
                and decision.change == ChangeKind.Changed
                and decision.field != MergeDecision.WHOLE_ELEMENT
                and decision.outcome.is_conflict
            ):
                decision = self.__try_merge(decision)
            resolved.append(decision)

        return resolved

    def __try_merge(self, decision: MergeDecision) -> MergeDecision:
        """
        Merges a conflicting script. If it does not work with the user's decisions, they
        are left out, so that the conflicts are open again.

        Args:
            decision (MergeDecision): The conflict.

        Returns:
            MergeDecision: The decision, unchanged if the script can not be merged.
        """

        for choices in (self.__choices, {}) if self.__choices else ({},):
            try:
                return self.__merge(decision, choices)
            except ValueError as error:
                self.log.warning(f"Can not merge '{decision.label}': {error}")

        return decision

    def __merge(self, decision: MergeDecision, choices: dict[str, str]) -> MergeDecision:
        """
        Merges a conflicting script.

        Args:
            decision (MergeDecision): The conflict.
            choices (dict[str, str]): Keys of decided conflicts mapped to their code.

        Raises:
            ValueError: When the script can not be compiled or the result is wrong.

        Returns:
            MergeDecision: The decision with the merged script.
        """

        base_tags, update_tags = self.__update_scripts.get_tags(decision.key)
        _, reskin_tags = self.__reskin_scripts.get_tags(decision.key)
        if not len(base_tags) == len(update_tags) == len(reskin_tags) == 1:
            raise ValueError("A frame has several scripts.")

        reskin_tag: jpype.JObject = reskin_tags[0]
        reskin: ScriptVersion = self.__read(self.__reskin, reskin_tag)
        merge: ScriptMerge = ScriptMerger.merge(
            self.__read(self.__base, base_tags[0]),
            self.__read(self.__update, update_tags[0]),
            reskin,
            ConflictChoice.Update
            if decision.outcome == MergeOutcome.ConflictUpdate
            else ConflictChoice.Reskin,
            choices,
        )

        bytecode: Optional[bytes] = None
        if not ScriptVersion.has_equal_code(merge.normalized, reskin.normalized):
            swf: jpype.JObject = self.__reskin.swf
            bytecode = ScriptCompiler.compile(swf, reskin_tag, merge.source)
            result: str = ScriptCompiler.normalize(swf, reskin_tag, merge.source)
            members: dict[str, str] = ScriptVersion.split(result)
            for conflict in merge.conflicts:
                # Code the user wrote has no version to compare it with.
                if conflict.name not in merge.normalized:
                    members.pop(conflict.name, None)
            if not ScriptVersion.has_equal_code(members, merge.normalized):
                raise ValueError("The compiled script differs from the merged one.")

        outcome: MergeOutcome = decision.outcome
        if merge.is_decided:
            outcome = (
                MergeOutcome.AlreadyPresent
                if bytecode is None and not merge.conflicts
                else MergeOutcome.Merged
            )

        return decision.model_copy(
            update={
                "outcome": outcome,
                "conflict_id": None if merge.is_decided else decision.conflict_id,
                "script": bytecode,
                "script_conflicts": merge.conflicts,
            }
        )

    @staticmethod
    def __read(document: SwfDocument, script_tag: jpype.JObject) -> ScriptVersion:
        """
        Args:
            document (SwfDocument): File of the script.
            script_tag (jpype.JObject): The script tag.

        Raises:
            ValueError: When the script can not be compiled.

        Returns:
            ScriptVersion: The script.
        """

        source: str = SwfDocument.decompile(script_tag)

        return ScriptVersion.create(
            source, ScriptCompiler.normalize(document.swf, script_tag, source)
        )
