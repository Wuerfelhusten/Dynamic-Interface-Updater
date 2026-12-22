"""
Copyright (c) Modding Forge
"""

import difflib
import hashlib
import logging
from typing import Optional

from core.swf.character_mapping import CharacterMapping
from core.swf.character_matcher import CharacterMatcher
from core.swf.match_mode import MatchMode
from core.swf.script_signature import ScriptSignature
from core.swf.swf_document import SwfDocument
from core.swf.tag_fingerprint import TagFingerprint
from core.update.element.change_kind import ChangeKind
from core.update.element.diff_context import DiffContext
from core.update.element.element_differ import ElementDiffer
from core.update.element.element_key import ElementKey
from core.update.element.element_labeler import ElementLabeler
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange
from core.update.element.swf_diff import SwfDiff
from core.update.merge.merge_decision import MergeDecision
from core.update.merge.merge_outcome import MergeOutcome
from core.update.merge.merge_policy import MergePolicy
from core.update.merge.ownership import Ownership
from core.update.merge.restyled_graphics import RestyledGraphics
from core.update.merge.three_way_merger import ThreeWayMerger
from core.update.merge.transfer_plan import TransferPlan
from core.update.merge.transfer_planner import TransferPlanner
from core.update.writer.swf_writer import SwfWriter
from core.update.writer.write_failure import WriteFailure

from .added_character_matcher import AddedCharacterMatcher
from .base_detector import BaseDetector
from .change_formatter import ChangeFormatter
from .model.file_handling import FileHandling
from .model.file_update_result import FileUpdateResult
from .model.file_update_status import FileUpdateStatus
from .model.update_bundle import UpdateBundle
from .model.update_file import UpdateFile
from .model.update_file_source import UpdateFileSource
from .model.update_result import UpdateResult
from .script_conflict_resolver import ScriptConflictResolver
from .script_extractor import ScriptExtractor
from .structure_guard import StructureGuard


class ReskinUpdater:
    """
    Updates a reskin with an update package: for every file, it recognizes the old
    version the reskin is based on, compares the update's changes with the reskin's
    field by field, writes the reskin's look into the new version and checks the
    written file. If a file can not be updated safely, nothing is given out.
    """

    log: logging.Logger = logging.getLogger("ReskinUpdater")

    __bundle: UpdateBundle
    __policy: MergePolicy

    def __init__(self, bundle: UpdateBundle, policy: MergePolicy) -> None:
        """
        Args:
            bundle (UpdateBundle): The update package.
            policy (MergePolicy): Decides conflicts.
        """

        self.__bundle = bundle
        self.__policy = policy

    def update(self, reskin_files: dict[str, bytes]) -> UpdateResult:
        """
        Updates the SWF files of a reskin.

        Args:
            reskin_files (dict[str, bytes]):
                Paths of the reskin's SWF files relative to the mod's data folder (with
                `/`) mapped to their contents.

        Returns:
            UpdateResult: Results of the files and the changed contents.
        """

        # Files the new version moved are found by their old paths as well.
        files_by_path: dict[str, UpdateFile] = {}
        for update_file in self.__bundle.package.files:
            for source in update_file.sources:
                if source.path is not None:
                    files_by_path[source.path.lower()] = update_file
        for update_file in self.__bundle.package.files:
            files_by_path[update_file.path.lower()] = update_file

        detections: dict[str, BaseDetector.Detection] = self.__detect_bases(
            reskin_files, files_by_path
        )
        results: list[FileUpdateResult] = []
        outputs: dict[str, bytes] = {}
        for path, data in sorted(reskin_files.items()):
            update_file: Optional[UpdateFile] = files_by_path.get(path.lower())
            if update_file is None:
                results.append(
                    FileUpdateResult(path=path, status=FileUpdateStatus.NotInUpdate)
                )
                continue

            self.log.info(f"Updating '{path}'...")
            try:
                file_result, output = self.__update_file(
                    path, data, update_file, detections.get(path)
                )
            # Isolation boundary: the other files are still checked, so that the report
            # lists every problem.
            except Exception as error:
                self.log.error(f"Failed to update '{path}': {error}", exc_info=True)
                file_result = FileUpdateResult(
                    path=path, status=FileUpdateStatus.Failed, error=str(error)
                )
                output = None

            if (
                update_file.path.lower() != path.lower()
                and not update_file.is_removed
                and update_file.handling != FileHandling.Exclude
            ):
                file_result = file_result.model_copy(
                    update={"output_path": update_file.path}
                )

            results.append(file_result)
            if output is not None:
                outputs[file_result.output_path or path] = output

        result = UpdateResult(files=results, outputs=outputs)
        # Files of different versions do not work together.
        if result.has_failed:
            self.log.error("Nothing is written, as the reskin could not be updated.")
            return UpdateResult(files=results, outputs={})

        return result

    def __detect_bases(
        self, reskin_files: dict[str, bytes], files_by_path: dict[str, UpdateFile]
    ) -> dict[str, BaseDetector.Detection]:
        """
        Detects the versions the files to merge are based on.

        Args:
            reskin_files (dict[str, bytes]): Paths of the reskin's files mapped to their
                contents.
            files_by_path (dict[str, UpdateFile]): Lower case paths mapped to the
                package's entries.

        Returns:
            dict[str, BaseDetector.Detection]: Paths mapped to the versions; files that
                can not be read are left out.
        """

        reskins: dict[str, SwfDocument] = {}
        candidates: dict[str, list[BaseDetector.Candidate]] = {}
        for path, data in reskin_files.items():
            update_file: Optional[UpdateFile] = files_by_path.get(path.lower())
            if (
                update_file is None
                or update_file.handling != FileHandling.Merge
                or not update_file.sources
                or update_file.target_package_path is None
            ):
                continue

            try:
                reskins[path] = SwfDocument.from_bytes(data)
            # Isolation boundary: updating the file reports the error.
            except Exception as error:
                self.log.warning(f"Failed to read '{path}': {error}")
                continue

            # A reskin updated before is based on the new version; listed first, so
            # that equal ranks prefer the old versions.
            contents: dict[str, str] = {
                self.__bundle.package.target_version: update_file.target_package_path
            }
            contents.update(
                {source.version: source.package_path for source in update_file.sources}
            )
            candidates[path] = [
                BaseDetector.Candidate(
                    version=version,
                    document=SwfDocument.from_bytes(
                        self.__bundle.contents[package_path]
                    ),
                )
                for version, package_path in contents.items()
            ]

        return BaseDetector.detect(reskins, candidates)

    def __update_file(
        self,
        path: str,
        data: bytes,
        update_file: UpdateFile,
        detection: Optional[BaseDetector.Detection],
    ) -> tuple[FileUpdateResult, Optional[bytes]]:
        """
        Updates a file of the reskin.

        Args:
            path (str): Path of the file.
            data (bytes): Content of the reskin's file.
            update_file (UpdateFile): The file's entry in the package.
            detection (Optional[BaseDetector.Detection]):
                Version the file is based on, if it could be read.

        Raises:
            ValueError: When the updated file lacks something the new version needs.

        Returns:
            tuple[FileUpdateResult, Optional[bytes]]:
                The result and the new content, if the file changes.
        """

        if update_file.handling != FileHandling.Merge:
            return self.__handle_file(path, data, update_file)

        if update_file.is_new:
            return FileUpdateResult(path=path, status=FileUpdateStatus.NewInUpdate), None

        if update_file.is_removed or update_file.target_package_path is None:
            return FileUpdateResult(
                path=path, status=FileUpdateStatus.RemovedInUpdate
            ), None

        target_data: bytes = self.__bundle.contents[update_file.target_package_path]
        sha256: str = hashlib.sha256(data).hexdigest()
        if sha256 == update_file.target_sha256:
            return FileUpdateResult(
                path=path, status=FileUpdateStatus.AlreadyUpdated
            ), None

        for source in update_file.sources:
            if sha256 == source.sha256:
                return (
                    FileUpdateResult(
                        path=path,
                        status=FileUpdateStatus.Replaced,
                        base_version=source.version,
                        base_score=1.0,
                    ),
                    target_data,
                )

        reskin: SwfDocument = SwfDocument.from_bytes(data)
        if detection is None:
            raise ValueError("The version the file is based on is unknown.")

        sources: dict[str, UpdateFileSource] = {
            source.version: source for source in update_file.sources
        }
        source: Optional[UpdateFileSource] = sources.get(detection.version)
        if source is None or source.identical or source.mapping is None:
            return (
                FileUpdateResult(
                    path=path,
                    status=FileUpdateStatus.AlreadyUpdated,
                    base_version=detection.version,
                    base_score=detection.score,
                ),
                None,
            )

        return self.__merge(
            path,
            detection,
            source.mapping,
            SwfDiff(changes=source.changes),
            reskin,
            SwfDocument.from_bytes(target_data),
        )

    def __handle_file(
        self, path: str, data: bytes, update_file: UpdateFile
    ) -> tuple[FileUpdateResult, Optional[bytes]]:
        """
        Handles a file the package's creator excluded or demands to be replaced.

        Args:
            path (str): Path of the file.
            data (bytes): Content of the reskin's file.
            update_file (UpdateFile): The file's entry in the package.

        Returns:
            tuple[FileUpdateResult, Optional[bytes]]:
                The result and the content to write: the reskin's file when excluded,
                the new version when replaced.
        """

        if (
            update_file.handling == FileHandling.Exclude
            or update_file.target_package_path is None
        ):
            return FileUpdateResult(path=path, status=FileUpdateStatus.Excluded), data

        if hashlib.sha256(data).hexdigest() == update_file.target_sha256:
            return FileUpdateResult(
                path=path, status=FileUpdateStatus.AlreadyUpdated
            ), None

        return (
            FileUpdateResult(path=path, status=FileUpdateStatus.ForcedReplaced),
            self.__bundle.contents[update_file.target_package_path],
        )

    def __merge(
        self,
        path: str,
        detection: BaseDetector.Detection,
        update_mapping: CharacterMapping,
        update_diff: SwfDiff,
        reskin: SwfDocument,
        update: SwfDocument,
    ) -> tuple[FileUpdateResult, Optional[bytes]]:
        """
        Writes the look of a reskin into the new version of a file and checks the
        result. Starting from the new version keeps everything its scripts rely on.

        Args:
            path (str): Path of the file.
            detection (BaseDetector.Detection): Old version the reskin is based on.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            update_diff (SwfDiff): Changes from the old to the new version.
            reskin (SwfDocument): The reskin.
            update (SwfDocument): New version of the file; changed in place.

        Raises:
            ValueError: When the result lacks something the new version needs.

        Returns:
            tuple[FileUpdateResult, Optional[bytes]]: The result and the new content.
        """

        base: SwfDocument = detection.document
        reskin_mapping: CharacterMapping = CharacterMatcher(
            base, reskin, MatchMode.SameLineage
        ).match()
        reskin_diff: SwfDiff = ElementDiffer(base, reskin, reskin_mapping).diff()
        existing: dict[int, int] = AddedCharacterMatcher.match(
            reskin, update, reskin_mapping, update_mapping
        )
        references: dict[str, str] = {
            f"{DiffContext.NEW_PREFIX}{reskin_id}": (
                f"{DiffContext.NEW_PREFIX}{update_id}"
            )
            for reskin_id, update_id in existing.items()
        }
        ownership = Ownership(
            frozenset(
                ScriptSignature.collect_strings(update)
                - ScriptSignature.collect_strings(base)
            )
        )
        decisions: list[MergeDecision] = ThreeWayMerger(
            self.__policy,
            path,
            {update_id: reskin_id for reskin_id, update_id in references.items()},
            ownership,
        ).merge(update_diff, reskin_diff)
        decisions = ScriptConflictResolver(
            base,
            update,
            reskin,
            update_mapping,
            reskin_mapping,
            self.__policy.script_choices,
        ).resolve(decisions)
        reskin_script_diffs: dict[str, str] = ReskinUpdater.__diff_reskin_scripts(
            base, reskin, reskin_mapping, decisions
        )
        plan: TransferPlan = TransferPlanner(
            path,
            references,
            {
                f"{DiffContext.NEW_PREFIX}{character_id}"
                for character_id in reskin.missing_ids
            },
            ownership,
            RestyledGraphics(base, update_diff, reskin_diff),
        ).plan(decisions, update_diff, reskin_diff)
        labeler = ElementLabeler(base)

        original: SwfDocument = SwfDocument.from_bytes(update.to_bytes())
        writer = SwfWriter(reskin, update, reskin_mapping, update_mapping, existing)
        failures: list[WriteFailure] = writer.write(
            [*plan.transfers, *plan.restored], reskin_diff, update_diff
        )
        output: bytes = update.to_bytes()
        written: SwfDocument = SwfDocument.from_bytes(output)
        ReskinUpdater.__guard(
            original,
            written,
            plan,
            update_mapping,
            writer.missing_ids,
            Ownership.find_lost_names(reskin_diff),
        )
        unverified: list[MergeDecision] = self.__verify(
            path,
            base,
            reskin,
            written,
            update_mapping,
            reskin_mapping,
            reskin_diff,
            plan,
            failures,
            writer,
        )

        updated_keys: set[ElementKey] = {change.key for change in update_diff.changes}
        result = FileUpdateResult(
            path=path,
            status=FileUpdateStatus.Updated,
            base_version=detection.version,
            base_score=detection.score,
            decisions=ReskinUpdater.__leave_out(decisions, plan.restored),
            failures=[
                *failures,
                *(
                    WriteFailure(
                        decision=skipped,
                        reason="The scripts of the new version may need it.",
                        kept=True,
                    )
                    for skipped in plan.skipped
                ),
            ],
            unverified=unverified,
            reskin_changes=sum(
                1 for change in reskin_diff.changes if change.key not in updated_keys
            ),
            unmatched_base=[
                labeler.get_label(base_id) for base_id in reskin_mapping.unmatched_source
            ],
            reskin_script_diffs=reskin_script_diffs,
        )

        return result, output

    @staticmethod
    def __leave_out(
        decisions: list[MergeDecision], restored: list[MergeDecision]
    ) -> list[MergeDecision]:
        """
        Args:
            decisions (list[MergeDecision]): Decisions about the update's changes.
            restored (list[MergeDecision]): Decisions that undo some of them.

        Returns:
            list[MergeDecision]: The decisions without those undone completely.
        """

        undone: set[tuple[ElementKey, str]] = {
            (decision.key, decision.field) for decision in restored if not decision.parts
        }

        return [
            decision
            for decision in decisions
            if (decision.key, decision.field) not in undone
        ]

    @staticmethod
    def __guard(
        update: SwfDocument,
        written: SwfDocument,
        plan: TransferPlan,
        update_mapping: CharacterMapping,
        missing_ids: set[int],
        instance_names: dict[ElementKey, str],
    ) -> None:
        """
        Makes sure that a written file still works with the new version.

        Args:
            update (SwfDocument): New version of the file.
            written (SwfDocument): The written file.
            plan (TransferPlan): The changes that were written.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            missing_ids (set[int]):
                Ids of characters the reskin places although they do not exist.
            instance_names (dict[ElementKey, str]):
                Slots whose instance the reskin removed or renamed mapped to its name.

        Raises:
            ValueError: When the file lacks something the new version needs.
        """

        scripts: set[ElementKey] = set()
        removed_instances: set[tuple[int, str]] = set()
        for transfer in plan.transfers:
            character_id: int = update_mapping.pairs.get(
                transfer.key.character_id, transfer.key.character_id
            )
            if transfer.key.kind in ScriptExtractor.SCRIPT_KINDS:
                scripts.add(
                    transfer.key.model_copy(update={"character_id": character_id})
                )
            elif transfer.key.kind == ElementKind.Slot:
                name: Optional[str] = instance_names.get(transfer.key)
                if name:
                    removed_instances.add((character_id, name))

        problems: list[str] = StructureGuard.check(
            update, written, scripts, removed_instances, missing_ids
        )
        if problems:
            raise ValueError(
                "The updated file would not work with the new version: "
                + " ".join(problems)
            )

    @staticmethod
    def __diff_reskin_scripts(
        base: SwfDocument,
        reskin: SwfDocument,
        mapping: CharacterMapping,
        decisions: list[MergeDecision],
    ) -> dict[str, str]:
        """
        Diffs the scripts the reskin changed where the update changed them as well.

        Args:
            base (SwfDocument): Old version the reskin is based on.
            reskin (SwfDocument): The reskin, not yet written.
            mapping (CharacterMapping): Old version mapped to the reskin.
            decisions (list[MergeDecision]): The decisions.

        Returns:
            dict[str, str]: Labels of the scripts mapped to unified diffs.
        """

        extractor = ScriptExtractor(base, reskin, mapping)
        diffs: dict[str, str] = {}
        for decision in decisions:
            if (
                decision.key.kind in ScriptExtractor.SCRIPT_KINDS
                and decision.reskin != decision.base
            ):
                old_source, reskin_source = extractor.extract(decision.key)
                diffs[decision.label] = "".join(
                    difflib.unified_diff(
                        (old_source or "").splitlines(keepends=True),
                        (reskin_source or "").splitlines(keepends=True),
                        fromfile=f"{decision.label} (old version)",
                        tofile=f"{decision.label} (reskin)",
                    )
                )

        return diffs

    def __verify(
        self,
        path: str,
        base: SwfDocument,
        reskin: SwfDocument,
        written: SwfDocument,
        update_mapping: CharacterMapping,
        reskin_mapping: CharacterMapping,
        reskin_diff: SwfDiff,
        plan: TransferPlan,
        failures: list[WriteFailure],
        writer: SwfWriter,
    ) -> list[MergeDecision]:
        """
        Checks the written file: merging the reskin into it again must find every
        written change already present.

        Args:
            path (str): Path of the file.
            base (SwfDocument): Old version the reskin is based on.
            reskin (SwfDocument): The reskin.
            written (SwfDocument): The written file, with the ids of the new version.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            reskin_mapping (CharacterMapping): Old version mapped to the reskin.
            reskin_diff (SwfDiff): Changes from the old version to the reskin.
            plan (TransferPlan): The changes that were written.
            failures (list[WriteFailure]): Changes that could not be written.
            writer (SwfWriter): Writer of the file, knowing the copied characters.

        Returns:
            list[MergeDecision]: Written changes whose result is missing.
        """

        mapped: set[int] = set(update_mapping.pairs.values())
        mapping: CharacterMapping = update_mapping.model_copy(
            update={
                "unmatched_target": [
                    character_id
                    for character_id in written.character_ids
                    if character_id not in mapped
                ]
            }
        )
        written_diff: SwfDiff = ElementDiffer(base, written, mapping).diff()
        checks: dict[ElementKey, dict[str, MergeOutcome]] = {}
        for check in ThreeWayMerger(self.__policy, path, writer.copied_references).merge(
            reskin_diff, written_diff
        ):
            checks.setdefault(check.key, {})[check.field] = check.outcome
        failed: set[tuple[ElementKey, str]] = {
            (failure.decision.key, failure.decision.field) for failure in failures
        }

        written_ids: dict[int, int] = {
            reskin_id: update_mapping.pairs[base_id]
            for base_id, reskin_id in reskin_mapping.pairs.items()
            if base_id in update_mapping.pairs
        } | writer.copied
        scripts = ScriptExtractor(base, written, mapping)
        unverified: list[MergeDecision] = []
        for decision in plan.transfers:
            identity: tuple[ElementKey, str] = (decision.key, decision.field)
            # Added characters are checked through the elements that use them.
            if (
                not decision.writes
                or identity in failed
                or (
                    decision.key.kind == ElementKind.Character
                    and decision.change == ChangeKind.Added
                )
            ):
                continue

            if (
                decision.key.kind == ElementKind.Character
                and decision.change == ChangeKind.Changed
            ):
                reskin_id: int = reskin_mapping.pairs[decision.key.character_id]
                written_id: int = update_mapping.pairs[decision.key.character_id]
                if TagFingerprint.compute(
                    reskin, reskin_id, written_ids
                ) != TagFingerprint.compute(written, written_id):
                    unverified.append(decision)
            elif decision.script is not None:
                _, script_tags = scripts.get_tags(decision.key)
                if [SwfDocument.get_action_bytes(tag) for tag in script_tags] != [
                    decision.script
                ]:
                    unverified.append(decision)
            elif not ReskinUpdater.__is_present(decision, checks.get(decision.key, {})):
                unverified.append(decision)

        unverified.extend(
            decision
            for decision in plan.restored
            if (decision.key, decision.field) not in failed
            and not ReskinUpdater.__is_restored(decision, written_diff)
        )

        if unverified:
            self.log.warning(f"{len(unverified)} change(s) of '{path}' not verified.")

        return unverified

    @staticmethod
    def __is_restored(decision: MergeDecision, written_diff: SwfDiff) -> bool:
        """
        Checks whether the update's change of a field was undone in the written file.

        Args:
            decision (MergeDecision): A decision that restores the look.
            written_diff (SwfDiff): Changes from the old version to the written file.

        Returns:
            bool: Whether the field, or its parts, are like in the reskin.
        """

        for change in written_diff.changes:
            if change.key != decision.key:
                continue

            if decision.field == MergeDecision.WHOLE_ELEMENT:
                return False

            field: Optional[FieldChange] = change.fields.get(decision.field)
            if field is None:
                return True

            wanted: dict[str, str] = (
                ChangeFormatter.split_structure(decision.update) or {}
            )
            after: dict[str, str] = ChangeFormatter.split_structure(field.after) or {}

            return bool(decision.parts) and all(
                wanted.get(part) == after.get(part) for part in decision.parts
            )

        return True

    @staticmethod
    def __is_present(decision: MergeDecision, outcomes: dict[str, MergeOutcome]) -> bool:
        """
        Checks whether the written file has the result of a decision. A decision about
        a whole element may come back as decisions about its fields, for example when
        an element the reskin removed was written back.

        Args:
            decision (MergeDecision): A written decision.
            outcomes (dict[str, MergeOutcome]):
                Fields of the decision's element mapped to the outcomes of merging the
                update into the written file again.

        Returns:
            bool: Whether the result is present.
        """

        if decision.field in outcomes:
            return outcomes[decision.field] == MergeOutcome.AlreadyPresent

        return (
            decision.field == MergeDecision.WHOLE_ELEMENT
            and bool(outcomes)
            and all(
                outcome == MergeOutcome.AlreadyPresent for outcome in outcomes.values()
            )
        )
