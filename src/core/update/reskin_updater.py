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
from core.swf.swf_document import SwfDocument
from core.update.element.change_kind import ChangeKind
from core.update.element.diff_context import DiffContext
from core.update.element.element_differ import ElementDiffer
from core.update.element.element_key import ElementKey
from core.update.element.element_labeler import ElementLabeler
from core.update.element.element_kind import ElementKind
from core.update.element.swf_diff import SwfDiff
from core.update.merge.merge_decision import MergeDecision
from core.update.merge.merge_outcome import MergeOutcome
from core.update.merge.merge_policy import MergePolicy
from core.update.merge.three_way_merger import ThreeWayMerger
from core.update.writer.swf_writer import SwfWriter
from core.update.writer.write_failure import WriteFailure

from .added_character_matcher import AddedCharacterMatcher
from .base_detector import BaseDetector
from .model.file_handling import FileHandling
from .model.file_update_result import FileUpdateResult
from .model.file_update_status import FileUpdateStatus
from .model.update_bundle import UpdateBundle
from .model.update_file import UpdateFile
from .model.update_file_source import UpdateFileSource
from .model.update_result import UpdateResult
from .script_extractor import ScriptExtractor
from .update_creator import UpdateCreator


class ReskinUpdater:
    """
    Updates a reskin with an update package: for every file, it recognizes the old
    version the reskin is based on, merges the update's changes with the reskin's
    field by field, writes the result and checks the written file.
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
                result, output = self.__update_file(path, data, update_file)
            # Isolation boundary: a file that can not be updated must not stop the
            # others; the error is reported instead.
            except Exception as error:
                self.log.error(f"Failed to update '{path}': {error}", exc_info=True)
                result = FileUpdateResult(
                    path=path, status=FileUpdateStatus.Failed, error=str(error)
                )
                output = None

            if (
                update_file.path.lower() != path.lower()
                and not update_file.is_removed
                and update_file.handling != FileHandling.Exclude
            ):
                result = result.model_copy(update={"output_path": update_file.path})

            results.append(result)
            if output is not None:
                outputs[result.output_path or path] = output

        return UpdateResult(files=results, outputs=outputs)

    def __update_file(
        self, path: str, data: bytes, update_file: UpdateFile
    ) -> tuple[FileUpdateResult, Optional[bytes]]:
        """
        Updates a file of the reskin.

        Args:
            path (str): Path of the file.
            data (bytes): Content of the reskin's file.
            update_file (UpdateFile): The file's entry in the package.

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
        update: SwfDocument = SwfDocument.from_bytes(target_data)
        target_version: str = self.__bundle.package.target_version
        sources: dict[str, UpdateFileSource] = {
            source.version: source for source in update_file.sources
        }
        # A reskin updated before has the ids of the new version and is recognized as
        # based on it; listed first, so that equal scores prefer the old versions.
        detection: BaseDetector.Detection = BaseDetector.detect(
            reskin,
            [
                (target_version, update),
                *(
                    (
                        source.version,
                        SwfDocument.from_bytes(
                            self.__bundle.contents[source.package_path]
                        ),
                    )
                    for source in update_file.sources
                ),
            ],
        )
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
            update,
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
        Merges the update's changes into a reskin and checks the written file.

        Args:
            path (str): Path of the file.
            detection (BaseDetector.Detection): Old version the reskin is based on.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            update_diff (SwfDiff): Changes from the old to the new version.
            reskin (SwfDocument): The reskin; changed in place.
            update (SwfDocument): New version of the file.

        Returns:
            tuple[FileUpdateResult, Optional[bytes]]: The result and the new content.
        """

        base: SwfDocument = detection.document
        reskin_diff: SwfDiff = ElementDiffer(base, reskin, detection.mapping).diff()
        existing: dict[int, int] = AddedCharacterMatcher.match(
            update, reskin, update_mapping, detection.mapping
        )
        decisions: list[MergeDecision] = ThreeWayMerger(
            self.__policy,
            path,
            {
                f"{DiffContext.NEW_PREFIX}{update_id}": (
                    f"{DiffContext.NEW_PREFIX}{reskin_id}"
                )
                for update_id, reskin_id in existing.items()
            },
        ).merge(update_diff, reskin_diff)

        # The reskin's scripts are read before the update is written into it.
        reskin_script_diffs: dict[str, str] = ReskinUpdater.__diff_reskin_scripts(
            base, reskin, detection.mapping, decisions
        )
        labeler = ElementLabeler(base)
        unmatched_base: list[str] = [
            labeler.get_label(base_id) for base_id in detection.mapping.unmatched_source
        ]

        writer = SwfWriter(update, reskin, update_mapping, detection.mapping, existing)
        failures: list[WriteFailure] = writer.write(decisions, update_diff, reskin_diff)
        written: SwfDocument = SwfDocument.from_bytes(reskin.to_bytes())
        unverified: list[MergeDecision] = self.__verify(
            path, base, written, update_diff, decisions, failures, writer
        )
        try:
            written.renumber_characters(
                ReskinUpdater.__get_update_ids(
                    written, update, update_mapping, detection.mapping, writer.copied
                )
            )
        # Checked before anything changes; the file stays usable with its own ids.
        except ValueError as error:
            self.log.warning(f"Kept the character ids of '{path}': {error}")
        output: bytes = written.to_bytes()

        updated_keys: set[ElementKey] = {change.key for change in update_diff.changes}
        result = FileUpdateResult(
            path=path,
            status=FileUpdateStatus.Updated,
            base_version=detection.version,
            base_score=detection.score,
            decisions=decisions,
            failures=failures,
            unverified=unverified,
            reskin_changes=sum(
                1 for change in reskin_diff.changes if change.key not in updated_keys
            ),
            unmatched_base=unmatched_base,
            reskin_script_diffs=reskin_script_diffs,
        )

        return result, output

    @staticmethod
    def __get_update_ids(
        written: SwfDocument,
        update: SwfDocument,
        update_mapping: CharacterMapping,
        reskin_mapping: CharacterMapping,
        copied: dict[int, int],
    ) -> dict[int, int]:
        """
        Gives the characters of the written reskin the ids of their counterparts in the
        new version. The reskin then is of the same lineage as the new version, which
        the next update compares it with by ids. Characters only in the reskin keep
        their ids unless the new version uses them; those get ids after all others.

        Args:
            written (SwfDocument): The written reskin.
            update (SwfDocument): New version of the file.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            reskin_mapping (CharacterMapping): Old version mapped to the reskin.
            copied (dict[int, int]):
                Characters only in the new version mapped to their copies in the reskin.

        Returns:
            dict[int, int]: Ids of the written reskin mapped to their new ids.
        """

        counterparts: dict[int, int] = {}
        for base_id, update_id in update_mapping.pairs.items():
            reskin_id: Optional[int] = reskin_mapping.get_target(base_id)
            if reskin_id is not None:
                counterparts[reskin_id] = update_id
        for update_id, reskin_id in copied.items():
            counterparts.setdefault(reskin_id, update_id)

        existing: set[int] = set(written.character_ids)
        ids: dict[int, int] = {}
        taken: set[int] = set()
        for reskin_id, update_id in sorted(counterparts.items()):
            if reskin_id in existing and update_id not in taken:
                ids[reskin_id] = update_id
                taken.add(update_id)

        reserved: set[int] = taken | set(update.character_ids)
        next_id: int = max(reserved | existing, default=0) + 1
        for reskin_id in sorted(existing - set(ids)):
            if reskin_id in reserved:
                ids[reskin_id] = next_id
                next_id += 1
            else:
                ids[reskin_id] = reskin_id

        return ids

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
                decision.key.kind in UpdateCreator.SCRIPT_KINDS
                and decision.outcome.is_conflict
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
        written: SwfDocument,
        update_diff: SwfDiff,
        decisions: list[MergeDecision],
        failures: list[WriteFailure],
        writer: SwfWriter,
    ) -> list[MergeDecision]:
        """
        Checks the written file: merging the update into it again must find every
        written change already present.

        Args:
            path (str): Path of the file.
            base (SwfDocument): Old version the reskin is based on.
            written (SwfDocument): The written file, still with the reskin's ids.
            update_diff (SwfDiff): Changes from the old to the new version.
            decisions (list[MergeDecision]): The decisions that were written.
            failures (list[WriteFailure]): Decisions that could not be written.
            writer (SwfWriter): Writer of the file, knowing the copied characters.

        Returns:
            list[MergeDecision]: Written decisions whose result is missing.
        """

        mapping: CharacterMapping = CharacterMatcher(
            base, written, MatchMode.SameLineage
        ).match()
        written_diff: SwfDiff = ElementDiffer(base, written, mapping).diff()
        checks: dict[ElementKey, dict[str, MergeOutcome]] = {}
        for check in ThreeWayMerger(self.__policy, path, writer.copied_references).merge(
            update_diff, written_diff
        ):
            checks.setdefault(check.key, {})[check.field] = check.outcome
        failed: set[tuple[ElementKey, str]] = {
            (failure.decision.key, failure.decision.field) for failure in failures
        }

        unverified: list[MergeDecision] = []
        for decision in decisions:
            identity: tuple[ElementKey, str] = (decision.key, decision.field)
            # Added characters are checked through the elements that use them.
            if (
                not decision.outcome.writes
                or identity in failed
                or (
                    decision.key.kind == ElementKind.Character
                    and decision.change == ChangeKind.Added
                )
            ):
                continue

            if not ReskinUpdater.__is_present(decision, checks.get(decision.key, {})):
                unverified.append(decision)

        if unverified:
            self.log.warning(f"{len(unverified)} change(s) of '{path}' not verified.")

        return unverified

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
