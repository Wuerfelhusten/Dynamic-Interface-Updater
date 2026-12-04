"""
Copyright (c) Modding Forge
"""

import logging
from typing import Optional

from pydantic import BaseModel, ConfigDict

from core.swf.character_mapping import CharacterMapping
from core.swf.character_matcher import CharacterMatcher
from core.swf.match_mode import MatchMode
from core.swf.swf_document import SwfDocument
from core.swf.tag_fingerprint import TagFingerprint
from core.update.element.element_differ import ElementDiffer


class BaseDetector:
    """
    Recognizes which old version of a file a reskin is based on: the version with the
    most characters that the reskin still has unchanged; among equal ones the version
    with the fewest differences to the reskin, scripts included.
    """

    MIN_SCORE: float = 0.5
    """Score below which the reskin is likely based on none of the versions."""

    class Detection(BaseModel, frozen=True):
        """
        Old version a reskin is based on.
        """

        model_config = ConfigDict(arbitrary_types_allowed=True)

        version: str
        """The old version."""

        document: SwfDocument
        """The old version's file."""

        mapping: CharacterMapping
        """Characters of the old version mapped to the reskin."""

        score: float
        """Share of the old version's characters found unchanged in the reskin."""

    log: logging.Logger = logging.getLogger("BaseDetector")

    @staticmethod
    def detect(
        reskin: SwfDocument, candidates: list[tuple[str, SwfDocument]]
    ) -> "BaseDetector.Detection":
        """
        Detects the old version a reskin is based on. Equal scores prefer the later
        version.

        Args:
            reskin (SwfDocument): The reskin.
            candidates (list[tuple[str, SwfDocument]]): Old versions with their files.

        Raises:
            ValueError: When there are no candidates.

        Returns:
            BaseDetector.Detection: The best matching old version.
        """

        best: Optional[BaseDetector.Detection] = None
        best_rank: tuple[float, int] = (0.0, 0)
        for version, document in candidates:
            mapping: CharacterMapping = CharacterMatcher(
                document, reskin, MatchMode.SameLineage
            ).match()
            score: float = BaseDetector.__score(document, reskin, mapping)
            differences: int = len(
                ElementDiffer(document, reskin, mapping).diff().changes
            )
            BaseDetector.log.debug(
                f"Version '{version}' scores {score:.3f} with {differences} "
                "difference(s)."
            )
            # Scores are rounded, so that a few changed characters weigh less than
            # differences the score does not see, like scripts.
            rank: tuple[float, int] = (round(score, 2), -differences)
            if best is None or rank >= best_rank:
                best_rank = rank
                best = BaseDetector.Detection(
                    version=version, document=document, mapping=mapping, score=score
                )

        if best is None:
            raise ValueError("No old versions to compare the reskin with.")

        if best.score < BaseDetector.MIN_SCORE:
            BaseDetector.log.warning(
                f"The reskin matches version '{best.version}' best, but only "
                f"{best.score:.0%} of its characters."
            )

        return best

    @staticmethod
    def __score(
        base: SwfDocument, reskin: SwfDocument, mapping: CharacterMapping
    ) -> float:
        """
        Args:
            base (SwfDocument): An old version.
            reskin (SwfDocument): The reskin.
            mapping (CharacterMapping): The old version mapped to the reskin.

        Returns:
            float: Share of the old version's defined characters that the reskin has
                unchanged.
        """

        defined: list[int] = [
            character_id
            for character_id in base.character_ids
            if base.has_definition(character_id)
        ]
        if not defined:
            return 0.0

        unchanged: int = 0
        for base_id in defined:
            reskin_id: Optional[int] = mapping.get_target(base_id)
            if (
                reskin_id is not None
                and reskin.has_definition(reskin_id)
                and TagFingerprint.compute(base, base_id, mapping.pairs)
                == TagFingerprint.compute(reskin, reskin_id)
            ):
                unchanged += 1

        return unchanged / len(defined)
