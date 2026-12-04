"""
Copyright (c) Modding Forge
"""

import logging
from collections import defaultdict
from typing import Optional

from core.swf.character_mapping import CharacterMapping
from core.swf.swf_document import SwfDocument
from core.swf.tag_fingerprint import TagFingerprint


class AddedCharacterMatcher:
    """
    Finds characters the new version added that the reskin already has, for example
    because the update was applied before or the reskinner added them in the same way:
    characters only in the new version are matched with characters only in the reskin
    by their fingerprints with mapped references, repeated until nothing changes.
    """

    log: logging.Logger = logging.getLogger("AddedCharacterMatcher")

    @staticmethod
    def match(
        update: SwfDocument,
        reskin: SwfDocument,
        update_mapping: CharacterMapping,
        reskin_mapping: CharacterMapping,
    ) -> dict[int, int]:
        """
        Matches the characters only the new version and the reskin have.

        Args:
            update (SwfDocument): New version of the file.
            reskin (SwfDocument): The reskin.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            reskin_mapping (CharacterMapping): Old version mapped to the reskin.

        Returns:
            dict[int, int]: Ids of the new version mapped to the reskin's ids.
        """

        # Characters of the new version that exist in the old one map over it.
        known: dict[int, int] = {}
        for base_id, update_id in update_mapping.pairs.items():
            reskin_id: Optional[int] = reskin_mapping.get_target(base_id)
            if reskin_id is not None:
                known[update_id] = reskin_id

        candidates: dict[tuple[str, str], list[int]] = defaultdict(list)
        for reskin_id in reskin_mapping.unmatched_target:
            if reskin.has_definition(reskin_id):
                candidates[
                    (
                        reskin.get_type(reskin_id),
                        TagFingerprint.compute(reskin, reskin_id) or "",
                    )
                ].append(reskin_id)

        matches: dict[int, int] = {}
        added: set[int] = set(update_mapping.unmatched_target)
        for name, update_id in update.imports.items():
            reskin_import: Optional[int] = reskin.imports.get(name)
            if update_id not in known and reskin_import is not None:
                known[update_id] = reskin_import
                if update_id in added:
                    matches[update_id] = reskin_import

        pending: list[int] = [
            update_id
            for update_id in update_mapping.unmatched_target
            if update.has_definition(update_id)
        ]
        found: bool = True
        while found:
            found = False
            for update_id in list(pending):
                fingerprint: Optional[str] = TagFingerprint.compute(
                    update, update_id, known
                )
                if fingerprint is None:
                    continue

                group: list[int] = candidates.get(
                    (update.get_type(update_id), fingerprint), []
                )
                if group:
                    reskin_id = group.pop(0)
                    known[update_id] = reskin_id
                    matches[update_id] = reskin_id
                    pending.remove(update_id)
                    found = True

        if matches:
            AddedCharacterMatcher.log.info(
                f"The reskin already has {len(matches)} character(s) of the update."
            )

        return matches
