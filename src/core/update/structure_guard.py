"""
Copyright (c) Modding Forge
"""

from collections import Counter

import jpype

from core.swf.structure_signature import StructureSignature
from core.swf.swf_document import SwfDocument
from core.update.element.element_key import ElementKey
from core.update.element.element_kind import ElementKind


class StructureGuard:
    """
    Checks that an updated file still has everything the new version's scripts rely on:
    all scripts, names, frames, exports and imports. A file that fails this check must
    not be given out.
    """

    FRAME_TAGS: frozenset[str] = frozenset({"DoAction", "FrameLabel"})
    """Names of the tags with the scripts and labels of frames."""

    @staticmethod
    def check(
        update: SwfDocument,
        written: SwfDocument,
        changed_scripts: set[ElementKey],
        removed_instances: set[tuple[int, str]],
        missing_ids: set[int],
    ) -> list[str]:
        """
        Checks a written file.

        Args:
            update (SwfDocument): New version of the file.
            written (SwfDocument): The new version with the reskin's look.
            changed_scripts (set[ElementKey]):
                Scripts that differ on purpose, addressed by the new version's ids.
            removed_instances (set[tuple[int, str]]):
                Timelines with the names of instances removed on purpose.
            missing_ids (set[int]): Ids used on purpose although they do not exist.

        Returns:
            list[str]: Descriptions of everything that is wrong.
        """

        return [
            *StructureGuard.__check_characters(update, written, missing_ids),
            *StructureGuard.__check_names(update, written),
            *StructureGuard.__check_class_scripts(update, written, changed_scripts),
            *StructureGuard.__check_timelines(
                update, written, changed_scripts, removed_instances
            ),
        ]

    @staticmethod
    def __check_characters(
        update: SwfDocument, written: SwfDocument, missing_ids: set[int]
    ) -> list[str]:
        """
        Args:
            update (SwfDocument): New version of the file.
            written (SwfDocument): The written file.
            missing_ids (set[int]): Ids used on purpose although they do not exist.

        Returns:
            list[str]: Characters that are missing, of another kind or used but missing.
        """

        written_ids: set[int] = set(written.character_ids)
        problems: list[str] = []
        for character_id in update.character_ids:
            if character_id not in written_ids:
                problems.append(f"Character {character_id} is missing.")
            elif StructureSignature.get_kind(
                update.get_type(character_id)
            ) != StructureSignature.get_kind(written.get_type(character_id)):
                problems.append(f"Character {character_id} is of another kind.")

        missing: set[int] = written.missing_ids - update.missing_ids - missing_ids
        if missing:
            problems.append(f"Used characters are missing: {sorted(missing)}.")

        return problems

    @staticmethod
    def __check_names(update: SwfDocument, written: SwfDocument) -> list[str]:
        """
        Args:
            update (SwfDocument): New version of the file.
            written (SwfDocument): The written file.

        Returns:
            list[str]: Missing exports and imports, and imports that do not load.
        """

        problems: list[str] = [
            f"Export '{name}' is missing."
            for name in update.exports
            if name not in written.exports
        ]
        problems += [
            f"Import '{name}' is missing."
            for name in update.imports
            if name not in written.imports
        ]
        # Skyrim loads only the first name of a tag; the new version's tags are trusted.
        known_tags: set[tuple[str, ...]] = StructureGuard.__get_import_tags(update)
        problems += [
            f"Imports {list(names)} share a tag; only the first one would load."
            for names in StructureGuard.__get_import_tags(written) - known_tags
            if len(names) > 1
        ]

        return problems

    @staticmethod
    def __get_import_tags(document: SwfDocument) -> set[tuple[str, ...]]:
        """
        Args:
            document (SwfDocument): A file.

        Returns:
            set[tuple[str, ...]]: Import names of every import tag.
        """

        return {
            tuple(str(name) for name in tag.names)
            for tag in document.swf.getTags()
            if str(tag.getTagName()).startswith("ImportAssets")
        }

    @staticmethod
    def __check_class_scripts(
        update: SwfDocument, written: SwfDocument, changed_scripts: set[ElementKey]
    ) -> list[str]:
        """
        Args:
            update (SwfDocument): New version of the file.
            written (SwfDocument): The written file.
            changed_scripts (set[ElementKey]): Scripts that differ on purpose.

        Returns:
            list[str]: Class scripts that are missing or differ.
        """

        written_scripts: dict[int, jpype.JObject] = written.class_scripts
        problems: list[str] = []
        for sprite_id, script in update.class_scripts.items():
            written_script = written_scripts.get(sprite_id)
            if written_script is None:
                problems.append(f"The class script of character {sprite_id} is missing.")
            elif ElementKey(
                kind=ElementKind.ClassScript, character_id=sprite_id
            ) not in changed_scripts and SwfDocument.get_action_bytes(
                script
            ) != SwfDocument.get_action_bytes(written_script):
                problems.append(f"The class script of character {sprite_id} differs.")

        return problems

    @staticmethod
    def __check_timelines(
        update: SwfDocument,
        written: SwfDocument,
        changed_scripts: set[ElementKey],
        removed_instances: set[tuple[int, str]],
    ) -> list[str]:
        """
        Args:
            update (SwfDocument): New version of the file.
            written (SwfDocument): The written file.
            changed_scripts (set[ElementKey]): Scripts that differ on purpose.
            removed_instances (set[tuple[int, str]]): Instances removed on purpose.

        Returns:
            list[str]: Timelines that lost labels, scripts or instances, or have an
                instance twice.
        """

        written_ids: set[int] = {SwfDocument.ROOT_ID, *written.character_ids}
        problems: list[str] = []
        for timeline_id in [SwfDocument.ROOT_ID, *update.character_ids]:
            if (
                timeline_id not in written_ids
                or not update.is_timeline(timeline_id)
                or not written.is_timeline(timeline_id)
            ):
                continue

            where: str = f"timeline {timeline_id}"
            written_tags: dict[tuple[int, str], list[str]] = (
                StructureGuard.__get_frame_tags(written, timeline_id)
            )
            for (frame, tag_name), values in StructureGuard.__get_frame_tags(
                update, timeline_id
            ).items():
                key = ElementKey(
                    kind=ElementKind.FrameScript, character_id=timeline_id, frame=frame
                )
                if key in changed_scripts and tag_name != "FrameLabel":
                    continue

                if written_tags.get((frame, tag_name)) != values:
                    problems.append(f"{tag_name} of frame {frame} of {where} differs.")

            instances: list[Counter[str]] = StructureGuard.__get_instances(
                update, timeline_id
            )
            written_instances: list[Counter[str]] = StructureGuard.__get_instances(
                written, timeline_id
            )
            # Frames may be cut from a timeline, which then stops at its last frame.
            for frame, (expected, actual) in enumerate(
                zip(instances, written_instances), start=1
            ):
                names: list[str] = sorted(
                    name
                    for name, count in expected.items()
                    if actual[name] != count
                    and (timeline_id, name) not in removed_instances
                )
                if names:
                    problems.append(
                        f"Instances {names} of {where} differ in frame {frame}."
                    )

        return problems

    @staticmethod
    def __get_frame_tags(
        document: SwfDocument, timeline_id: int
    ) -> dict[tuple[int, str], list[str]]:
        """
        Args:
            document (SwfDocument): A file.
            timeline_id (int): Id of a timeline.

        Returns:
            dict[tuple[int, str], list[str]]: Frames and tag names mapped to the labels
                or the bytecode in the frame.
        """

        timeline: jpype.JObject = (
            document.swf
            if timeline_id == SwfDocument.ROOT_ID
            else document.get_tag(timeline_id)
        )
        frame: int = 1
        frame_tags: dict[tuple[int, str], list[str]] = {}
        for tag in timeline.getTags():
            tag_name: str = str(tag.getTagName())
            if tag_name == "ShowFrame":
                frame += 1
            elif tag_name in StructureGuard.FRAME_TAGS:
                frame_tags.setdefault((frame, tag_name), []).append(
                    str(tag.getLabelName())
                    if tag_name == "FrameLabel"
                    else SwfDocument.get_action_bytes(tag).hex()
                )

        return frame_tags

    @staticmethod
    def __get_instances(document: SwfDocument, timeline_id: int) -> list[Counter[str]]:
        """
        Args:
            document (SwfDocument): A file.
            timeline_id (int): Id of a timeline.

        Returns:
            list[Counter[str]]: Numbers of the named instances shown in every frame.
        """

        return [
            Counter(
                str(state.instanceName)
                for state in frame.layers.values()
                if state.instanceName is not None and str(state.instanceName)
            )
            for frame in document.get_timeline(timeline_id).getFrames()
        ]
