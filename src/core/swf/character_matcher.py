"""
Copyright (c) Modding Forge
"""

import logging
from collections import Counter, defaultdict
from typing import Optional

from .character_mapping import CharacterMapping
from .match_mode import MatchMode
from .match_rule import MatchRule
from .order_aligner import OrderAligner
from .structure_signature import StructureSignature
from .swf_document import SwfDocument
from .tag_fingerprint import TagFingerprint


class CharacterMatcher:
    """
    Matches the characters of two SWF files without relying on their ids, which Flash
    changes on every build. Rules are applied repeatedly until no further match is
    found; ambiguous characters stay unmatched instead of being guessed.
    """

    log: logging.Logger = logging.getLogger("CharacterMatcher")

    __source: SwfDocument
    __target: SwfDocument
    __mode: MatchMode
    __pairs: dict[int, int]
    __matched_targets: set[int]
    __rules: dict[int, MatchRule]
    __contradictions: dict[int, int]
    __expanded_timelines: set[int]
    __source_fingerprints: dict[int, str]
    __target_fingerprints: dict[int, str]
    __placements: "dict[tuple[bool, int], CharacterMatcher.__Placements]"

    def __init__(
        self, source: SwfDocument, target: SwfDocument, mode: MatchMode
    ) -> None:
        """
        Args:
            source (SwfDocument): File whose characters are matched.
            target (SwfDocument): File the characters are matched in.
            mode (MatchMode): Relation between both files.
        """

        self.__source = source
        self.__target = target
        self.__mode = mode
        self.__pairs = {}
        self.__matched_targets = set()
        self.__rules = {}
        self.__contradictions = {}
        self.__expanded_timelines = set()
        self.__source_fingerprints = {}
        self.__target_fingerprints = {}
        self.__placements = {}

    def match(self) -> CharacterMapping:
        """
        Matches the characters of both files.

        Returns:
            CharacterMapping: The result.
        """

        mapping: CharacterMapping
        if self.__mode == MatchMode.SeparateBuilds:
            self.__reset()
            self.__match_names()
            self.__match_contents()
            mapping = self.__create_mapping()
        else:
            mapping = self.__match_lineage()

        self.log.debug(
            f"Matched {len(mapping.pairs)} of {len(self.__source.character_ids)} "
            f"character(s) ({dict(Counter(mapping.rules.values()))}); "
            f"{len(mapping.unmatched_source)} unmatched in the source, "
            f"{len(mapping.unmatched_target)} in the target."
        )

        return mapping

    def __match_lineage(self) -> CharacterMapping:
        """
        Matches files of the same lineage once by ids and, unless all fit, once by the
        order of the definitions, which survives shifted ids. The placements tell which
        one is right.

        Returns:
            CharacterMapping: The better result, the one by ids if both are equal.
        """

        self.__reset()
        self.__match_same_ids()
        self.__match_names()
        self.__match_contents()
        by_id: CharacterMapping = self.__create_mapping()
        id_score: tuple[int, int] = self.__score()
        if id_score[1] == 0:
            return by_id

        self.__reset()
        self.__match_names()
        self.__match_leaf_contents()
        for source_id, target_id in OrderAligner.align(
            self.__source, self.__target, self.__pairs
        ):
            self.__add(source_id, target_id, MatchRule.Order)
        self.__match_contents()
        by_order: CharacterMapping = self.__create_mapping()
        order_score: tuple[int, int] = self.__score()
        self.log.debug(
            f"Placements (consistent, contradicting) by id: {id_score}, by order: "
            f"{order_score}."
        )

        return (
            by_order
            if order_score[0] - order_score[1] > id_score[0] - id_score[1]
            else by_id
        )

    def __reset(self) -> None:
        """
        Forgets all matches.
        """

        self.__pairs = {SwfDocument.ROOT_ID: SwfDocument.ROOT_ID}
        self.__matched_targets = {SwfDocument.ROOT_ID}
        self.__rules = {}
        self.__contradictions = {}
        self.__expanded_timelines = set()
        self.__source_fingerprints = {}

    def __match_contents(self) -> None:
        """
        Matches by contents and placements until no further match is found.
        """

        found: bool = True
        while found:
            # Every rule runs in each pass; a match of one rule can enable the others.
            found_leaves: bool = self.__match_leaf_contents()
            found_children: bool = self.__match_children()
            found_fingerprints: bool = self.__match_fingerprints()
            found = found_leaves or found_children or found_fingerprints

    def __score(self) -> tuple[int, int]:
        """
        Checks the matches against the placements at equal places of matched timelines
        and the names of the characters.

        Returns:
            tuple[int, int]: Numbers of consistent and contradicting pieces of evidence.
        """

        consistent: int = 0
        contradicting: int = len(self.__contradictions)
        for source_id, target_id in self.__pairs.items():
            if not self.__source.is_timeline(source_id):
                continue

            source_slots: dict[tuple[int, int], tuple[int, Optional[str]]] = (
                self.__get_placements(self.__source, source_id).slots
            )
            target_slots: dict[tuple[int, int], tuple[int, Optional[str]]] = (
                self.__get_placements(self.__target, target_id).slots
            )
            for slot, (source_child_id, source_name) in source_slots.items():
                target_child_id, target_name = target_slots.get(slot, (None, None))
                if (
                    self.__pairs.get(source_child_id) == target_child_id
                    and source_name == target_name
                ):
                    consistent += 1
                else:
                    contradicting += 1

        return consistent, contradicting

    def __create_mapping(self) -> CharacterMapping:
        """
        Returns:
            CharacterMapping: The current matches.
        """

        return CharacterMapping(
            pairs={
                source_id: target_id
                for source_id, target_id in self.__pairs.items()
                if source_id != SwfDocument.ROOT_ID
            },
            rules=dict(self.__rules),
            unmatched_source=[
                source_id
                for source_id in self.__source.character_ids
                if source_id not in self.__pairs
            ],
            unmatched_target=[
                target_id
                for target_id in self.__target.character_ids
                if target_id not in self.__matched_targets
            ],
            contradictions=dict(self.__contradictions),
        )

    def __add(self, source_id: int, target_id: int, rule: MatchRule) -> bool:
        """
        Adds a match unless one of both characters is matched already or their types
        differ. Records names that contradict an earlier match.

        Args:
            source_id (int): Id of the source character.
            target_id (int): Id of the target character.
            rule (MatchRule): Rule that matched both.

        Returns:
            bool: Whether the match was added.
        """

        if source_id in self.__pairs or target_id in self.__matched_targets:
            if rule == MatchRule.Name and self.__pairs.get(source_id) != target_id:
                self.__contradictions[source_id] = target_id

            return False

        if not self.__has_equal_type(source_id, target_id):
            return False

        self.__pairs[source_id] = target_id
        self.__matched_targets.add(target_id)
        self.__rules[source_id] = rule

        return True

    def __has_equal_type(self, source_id: int, target_id: int) -> bool:
        """
        Args:
            source_id (int): Id of the source character.
            target_id (int): Id of the target character.

        Returns:
            bool: Whether both are of the same kind; redrawn graphics may have another
                type.
        """

        return StructureSignature.get_kind(
            self.__source.get_type(source_id)
        ) == StructureSignature.get_kind(self.__target.get_type(target_id))

    def __match_same_ids(self) -> None:
        """
        Matches characters with equal ids, for files of the same lineage.
        """

        for character_id in set(self.__source.character_ids) & set(
            self.__target.character_ids
        ):
            self.__add(character_id, character_id, MatchRule.SameId)

    def __match_names(self) -> None:
        """
        Matches exported and imported characters by their names.
        """

        source_ids: set[int] = set(self.__source.character_ids)
        target_ids: set[int] = set(self.__target.character_ids)

        for source_names, target_names in (
            (self.__source.exports, self.__target.exports),
            (self.__source.imports, self.__target.imports),
        ):
            for name, source_id in source_names.items():
                target_id: Optional[int] = target_names.get(name)
                if target_id in target_ids and source_id in source_ids:
                    self.__add(source_id, target_id, MatchRule.Name)

    def __match_leaf_contents(self) -> bool:
        """
        Matches unmatched characters without references by their content, if it is
        unique in both files.

        Returns:
            bool: Whether a match was added.
        """

        source_leaves: dict[bytes, list[int]] = self.__group_leaves(
            self.__source, set(self.__pairs)
        )
        target_leaves: dict[bytes, list[int]] = self.__group_leaves(
            self.__target, self.__matched_targets
        )

        found: bool = False
        for content, source_ids in source_leaves.items():
            target_ids: list[int] = target_leaves.get(content, [])
            if len(source_ids) == 1 and len(target_ids) == 1:
                found = (
                    self.__add(source_ids[0], target_ids[0], MatchRule.LeafContent)
                    or found
                )

        return found

    def __match_children(self) -> bool:
        """
        Matches the characters placed on matched timelines: by instance names unique in
        the whole timeline, then by instance names unique in a frame, then by frame and
        depth, unless both placements carry different instance names.

        Returns:
            bool: Whether a match was added.
        """

        found: bool = False
        for source_id, target_id in list(self.__pairs.items()):
            if source_id in self.__expanded_timelines or not self.__source.is_timeline(
                source_id
            ):
                continue

            self.__expanded_timelines.add(source_id)
            source: CharacterMatcher.__Placements = self.__get_placements(
                self.__source, source_id
            )
            target: CharacterMatcher.__Placements = self.__get_placements(
                self.__target, target_id
            )

            for source_names, target_names in (
                (source.names, target.names),
                (source.frame_names, target.frame_names),
            ):
                for name, source_ids in source_names.items():
                    target_ids: set[int] = target_names.get(name, set())
                    if len(source_ids) == 1 and len(target_ids) == 1:
                        found = (
                            self.__add(
                                next(iter(source_ids)),
                                next(iter(target_ids)),
                                MatchRule.InstanceName,
                            )
                            or found
                        )

            for slot, (source_child_id, source_name) in source.slots.items():
                target_slot: Optional[tuple[int, Optional[str]]] = target.slots.get(slot)
                if target_slot is None:
                    continue

                target_child_id, target_name = target_slot
                # Different instances that took over a depth are no counterparts.
                if source_name and target_name and source_name != target_name:
                    continue

                found = (
                    self.__add(source_child_id, target_child_id, MatchRule.Slot) or found
                )

        return found

    class __Placements:
        """
        Placements of a timeline, indexed for matching.
        """

        names: dict[object, set[int]]
        """Instance names mapped to the characters placed under them."""

        frame_names: dict[object, set[int]]
        """Frames with instance names mapped to the characters placed under them."""

        slots: dict[tuple[int, int], tuple[int, Optional[str]]]
        """Frames with depths mapped to the placed characters and instance names."""

        def __init__(self) -> None:
            """
            Starts without placements.
            """

            self.names = defaultdict(set)
            self.frame_names = defaultdict(set)
            self.slots = {}

    def __get_placements(
        self, document: SwfDocument, timeline_id: int
    ) -> "CharacterMatcher.__Placements":
        """
        Gets the (cached) placements of a timeline.

        Args:
            document (SwfDocument): The source or the target.
            timeline_id (int): Id of the timeline.

        Returns:
            CharacterMatcher.__Placements: The indexed placements.
        """

        key: tuple[bool, int] = (document is self.__source, timeline_id)
        if key not in self.__placements:
            self.__placements[key] = CharacterMatcher.__collect(document, timeline_id)

        return self.__placements[key]

    @staticmethod
    def __collect(
        document: SwfDocument, timeline_id: int
    ) -> "CharacterMatcher.__Placements":
        """
        Indexes the placements of a timeline.

        Args:
            document (SwfDocument): The file.
            timeline_id (int): Id of the timeline.

        Returns:
            CharacterMatcher.__Placements: The indexed placements.
        """

        placements = CharacterMatcher.__Placements()
        character_ids: set[int] = set(document.character_ids)
        for placement in document.get_placements(timeline_id):
            # Deleting a character in FFDec can leave placements of it behind.
            if placement.character_id not in character_ids:
                continue

            placements.slots[(placement.frame, placement.depth)] = (
                placement.character_id,
                placement.instance_name,
            )
            if placement.instance_name is not None:
                placements.names[placement.instance_name].add(placement.character_id)
                placements.frame_names[(placement.frame, placement.instance_name)].add(
                    placement.character_id
                )

        return placements

    def __match_fingerprints(self) -> bool:
        """
        Matches unmatched characters whose content is equal after mapping their
        references, if the fingerprint is unique among the unmatched characters.

        Returns:
            bool: Whether a match was added.
        """

        source_groups: dict[tuple[str, str], list[int]] = defaultdict(list)
        for source_id in self.__source.character_ids:
            if source_id in self.__pairs or not self.__source.has_definition(source_id):
                continue

            fingerprint: Optional[str] = self.__get_source_fingerprint(source_id)
            if fingerprint is not None:
                source_groups[(self.__source.get_type(source_id), fingerprint)].append(
                    source_id
                )

        if not source_groups:
            return False

        target_groups: dict[tuple[str, str], list[int]] = defaultdict(list)
        for target_id in self.__target.character_ids:
            if target_id in self.__matched_targets or not self.__target.has_definition(
                target_id
            ):
                continue

            target_groups[
                (
                    self.__target.get_type(target_id),
                    self.__get_target_fingerprint(target_id),
                )
            ].append(target_id)

        found: bool = False
        for key, source_ids in source_groups.items():
            target_ids: list[int] = target_groups.get(key, [])
            if len(source_ids) == 1 and len(target_ids) == 1:
                found = (
                    self.__add(source_ids[0], target_ids[0], MatchRule.Fingerprint)
                    or found
                )

        return found

    def __get_source_fingerprint(self, source_id: int) -> Optional[str]:
        """
        Gets the fingerprint of a source character with its references mapped to the
        target. Cached once all references are matched, as matches never change.

        Args:
            source_id (int): Id of the source character.

        Returns:
            Optional[str]: The fingerprint, or None while a reference is unmatched.
        """

        if source_id not in self.__source_fingerprints:
            fingerprint: Optional[str] = TagFingerprint.compute(
                self.__source, source_id, self.__pairs
            )
            if fingerprint is None:
                return None

            self.__source_fingerprints[source_id] = fingerprint

        return self.__source_fingerprints[source_id]

    def __get_target_fingerprint(self, target_id: int) -> str:
        """
        Gets the (cached) fingerprint of a target character.

        Args:
            target_id (int): Id of the target character.

        Returns:
            str: The fingerprint.
        """

        if target_id not in self.__target_fingerprints:
            fingerprint: Optional[str] = TagFingerprint.compute(self.__target, target_id)
            # Without a mapping, the fingerprint is always computed.
            self.__target_fingerprints[target_id] = fingerprint or ""

        return self.__target_fingerprints[target_id]

    @staticmethod
    def __group_leaves(
        document: SwfDocument, matched_ids: set[int]
    ) -> dict[bytes, list[int]]:
        """
        Groups the unmatched characters without references by their content.

        Args:
            document (SwfDocument): File of the characters.
            matched_ids (set[int]): Ids of the file that are matched already.

        Returns:
            dict[bytes, list[int]]: Contents mapped to the ids of the characters.
        """

        groups: dict[bytes, list[int]] = defaultdict(list)
        for character_id in document.character_ids:
            if (
                character_id in matched_ids
                or not document.has_definition(character_id)
                or document.get_references(character_id)
            ):
                continue

            groups[document.get_content(character_id)].append(character_id)

        return groups
