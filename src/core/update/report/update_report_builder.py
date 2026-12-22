"""
Copyright (c) Modding Forge
"""

from typing import Optional

from core.update.base_detector import BaseDetector
from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange
from core.update.merge.merge_decision import MergeDecision
from core.update.merge.merge_outcome import MergeOutcome
from core.update.model.file_update_result import FileUpdateResult
from core.update.model.file_update_status import FileUpdateStatus
from core.update.model.update_bundle import UpdateBundle
from core.update.model.update_file import UpdateFile
from core.update.model.update_file_source import UpdateFileSource
from core.update.model.update_result import UpdateResult
from core.update.script_extractor import ScriptExtractor

from .file_report import FileReport
from .restyle_item import RestyleItem
from .script_report import ScriptReport
from .update_report import UpdateReport


class UpdateReportBuilder:
    """
    Builds the report of an update from the package and the result.
    """

    VISIBLE_TYPE_PREFIXES: tuple[str, ...] = (
        "DefineShape",
        "DefineBits",
        "DefineSprite",
        "DefineEditText",
        "DefineText",
        "DefineButton",
        "DefineMorphShape",
        "DefineVideoStream",
    )
    """Type prefixes of characters that are visible and may need restyling."""

    CLASS_PREFIX: str = "__Packages."
    """Label prefix of sprites that only hold ActionScript 2 classes."""

    @staticmethod
    def build(
        bundle: UpdateBundle, result: UpdateResult, tool_version: str
    ) -> UpdateReport:
        """
        Builds the report.

        Args:
            bundle (UpdateBundle): The applied package.
            result (UpdateResult): The result of applying it.
            tool_version (str): Version of the tool that applied it.

        Returns:
            UpdateReport: The report.
        """

        certain_versions: set[str] = {
            file_result.base_version
            for file_result in result.files
            if file_result.base_version is not None
            and (file_result.base_score or 0) >= BaseDetector.MIN_SCORE
        }
        files: dict[str, UpdateFile] = {
            update_file.path.lower(): update_file for update_file in bundle.package.files
        }

        return UpdateReport(
            mod_name=bundle.package.mod_name,
            target_version=bundle.package.target_version,
            source_versions=bundle.package.source_versions,
            tool_version=tool_version,
            has_failed=result.has_failed,
            files=[
                UpdateReportBuilder.__build_file(
                    bundle,
                    file_result,
                    files.get(file_result.path.lower()),
                    certain_versions,
                )
                for file_result in result.files
            ],
        )

    @staticmethod
    def __build_file(
        bundle: UpdateBundle,
        result: FileUpdateResult,
        update_file: Optional[UpdateFile],
        certain_versions: set[str],
    ) -> FileReport:
        """
        Builds the section of a file.

        Args:
            bundle (UpdateBundle): The applied package.
            result (FileUpdateResult): The file's result.
            update_file (Optional[UpdateFile]): The file's entry in the package, if any.
            certain_versions (set[str]):
                Old versions that files of the reskin match clearly.

        Returns:
            FileReport: The section.
        """

        source: Optional[UpdateFileSource] = None
        if update_file is not None:
            source = next(
                (s for s in update_file.sources if s.version == result.base_version),
                None,
            )
        update_changes: dict[ElementKey, ElementChange] = (
            {} if source is None else {change.key: change for change in source.changes}
        )
        script_diffs: dict[ElementKey, str] = {}
        if source is not None:
            for script in source.scripts:
                script_diffs[script.key] = bundle.contents.get(
                    script.diff_path, b""
                ).decode("utf-8")

        written: list[MergeDecision] = [
            decision
            for decision in result.decisions
            if decision.writes and decision.key.kind not in ScriptExtractor.SCRIPT_KINDS
        ]

        return FileReport(
            path=result.path,
            status=result.status,
            base_version=result.base_version,
            base_score=result.base_score,
            uncertain_base=(
                result.status == FileUpdateStatus.Updated
                and result.base_version not in certain_versions
            ),
            conflicts=[d for d in result.decisions if d.outcome.is_conflict],
            decided_scripts=[
                decision
                for decision in result.decisions
                if decision.script_conflicts and not decision.outcome.is_conflict
            ],
            restyle=UpdateReportBuilder.__find_restyle(result.decisions, update_changes),
            applied=UpdateReportBuilder.__group_decisions(written, update_changes),
            already_present=sum(
                1
                for decision in result.decisions
                if decision.outcome == MergeOutcome.AlreadyPresent
            ),
            scripts=[
                ScriptReport(
                    label=decision.label,
                    outcome=decision.outcome,
                    written=decision.writes,
                    update_diff=script_diffs.get(decision.key, ""),
                    reskin_diff=result.reskin_script_diffs.get(decision.label),
                )
                for decision in result.decisions
                if decision.key.kind in ScriptExtractor.SCRIPT_KINDS
            ],
            failures=[failure for failure in result.failures if not failure.kept],
            kept=[failure for failure in result.failures if failure.kept],
            unverified=result.unverified,
            unmatched_base=result.unmatched_base,
            reskin_changes=result.reskin_changes,
            error=result.error,
        )

    @staticmethod
    def __find_restyle(
        decisions: list[MergeDecision], update_changes: dict[ElementKey, ElementChange]
    ) -> list[RestyleItem]:
        """
        Finds the visible characters the update added to the reskin.

        Args:
            decisions (list[MergeDecision]): The file's decisions.
            update_changes (dict[ElementKey, ElementChange]): The update's changes.

        Returns:
            list[RestyleItem]: The added visible characters.
        """

        items: list[RestyleItem] = []
        for decision in decisions:
            if not (
                decision.key.kind == ElementKind.Character
                and decision.change == ChangeKind.Added
                and decision.outcome.writes
            ):
                continue

            change: Optional[ElementChange] = update_changes.get(decision.key)
            type_change: Optional[FieldChange] = (
                None if change is None else change.fields.get("type")
            )
            character_type: str = (
                "" if type_change is None else (type_change.after or "")
            )
            if character_type.startswith(
                UpdateReportBuilder.VISIBLE_TYPE_PREFIXES
            ) and not decision.label.startswith(UpdateReportBuilder.CLASS_PREFIX):
                items.append(RestyleItem(label=decision.label, type=character_type))

        return items

    @staticmethod
    def __group_decisions(
        decisions: list[MergeDecision], update_changes: dict[ElementKey, ElementChange]
    ) -> list[ElementChange]:
        """
        Groups written decisions by element, with the fields written.

        Args:
            decisions (list[MergeDecision]): Written decisions.
            update_changes (dict[ElementKey, ElementChange]): The update's changes.

        Returns:
            list[ElementChange]: One change per element, in the order of the decisions.
        """

        grouped: dict[ElementKey, ElementChange] = {}
        for decision in decisions:
            existing: Optional[ElementChange] = grouped.get(decision.key)
            fields: dict[str, FieldChange] = (
                {} if existing is None else dict(existing.fields)
            )
            if decision.field != MergeDecision.WHOLE_ELEMENT:
                fields[decision.field] = FieldChange(
                    before=decision.base, after=decision.update
                )
            else:
                update_change: Optional[ElementChange] = update_changes.get(decision.key)
                type_change: Optional[FieldChange] = (
                    None if update_change is None else update_change.fields.get("type")
                )
                if type_change is not None:
                    fields["type"] = type_change

            grouped[decision.key] = ElementChange(
                key=decision.key,
                kind=decision.change,
                label=decision.label,
                fields=fields,
            )

        return list(grouped.values())
