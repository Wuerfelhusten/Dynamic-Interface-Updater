"""
Copyright (c) Modding Forge
"""

import logging
from collections import Counter
from typing import Optional

from pydantic import BaseModel, ConfigDict

from core.swf.script_signature import ScriptSignature
from core.swf.swf_document import SwfDocument


class BaseDetector:
    """
    Recognizes which version of a mod the files of a reskin are based on, by the class
    scripts, which reskinners rarely change. Files whose scripts do not decide follow
    the other files of the reskin, then the version with the most equal contents.
    """

    MIN_SCORE: float = 0.5
    """Score below which the reskin is likely based on none of the versions."""

    class Candidate(BaseModel, frozen=True):
        """
        Version of a file a reskin may be based on.
        """

        model_config = ConfigDict(arbitrary_types_allowed=True)

        version: str
        """The version."""

        document: SwfDocument
        """The version's file."""

    class Detection(BaseModel, frozen=True):
        """
        Version a file of a reskin is based on.
        """

        model_config = ConfigDict(arbitrary_types_allowed=True)

        version: str
        """The version."""

        document: SwfDocument
        """The version's file."""

        score: float
        """
        Share of the version's class scripts found unchanged in the reskin; of its
        characters if it has no class scripts.
        """

    log: logging.Logger = logging.getLogger("BaseDetector")

    @staticmethod
    def detect(
        reskins: dict[str, SwfDocument],
        candidates: dict[str, list["BaseDetector.Candidate"]],
    ) -> dict[str, "BaseDetector.Detection"]:
        """
        Detects the versions the files of a reskin are based on. If nothing decides, the
        later candidate is taken.

        Args:
            reskins (dict[str, SwfDocument]): Paths mapped to the reskin's files.
            candidates (dict[str, list[BaseDetector.Candidate]]):
                Paths mapped to the versions of the files.

        Raises:
            ValueError: When a file has no candidates.

        Returns:
            dict[str, BaseDetector.Detection]: Paths mapped to the detected versions.
        """

        equal_scripts: dict[str, dict[str, tuple[int, int]]] = {}
        votes: Counter[str] = Counter()
        for path, reskin in reskins.items():
            if not candidates[path]:
                raise ValueError(f"No old versions to compare '{path}' with.")

            equal_scripts[path] = BaseDetector.__count_equal_scripts(
                reskin, candidates[path]
            )
            for version, (equal, _) in equal_scripts[path].items():
                votes[version] += equal

        detections: dict[str, BaseDetector.Detection] = {}
        for path, reskin in reskins.items():
            detections[path] = BaseDetector.__decide(
                path, reskin, candidates[path], equal_scripts[path], votes
            )

        return detections

    @staticmethod
    def __decide(
        path: str,
        reskin: SwfDocument,
        candidates: list["BaseDetector.Candidate"],
        equal_scripts: dict[str, tuple[int, int]],
        votes: Counter[str],
    ) -> "BaseDetector.Detection":
        """
        Decides the version of a file.

        Args:
            path (str): Path of the file.
            reskin (SwfDocument): The reskin's file.
            candidates (list[BaseDetector.Candidate]): Versions of the file.
            equal_scripts (dict[str, tuple[int, int]]):
                Versions mapped to the numbers of equal and of all class scripts.
            votes (Counter[str]): Versions mapped to equal scripts in all files.

        Returns:
            BaseDetector.Detection: The version.
        """

        best: Optional[BaseDetector.Detection] = None
        best_rank: tuple[int, int, float] = (0, 0, 0.0)
        for candidate in candidates:
            equal, count = equal_scripts[candidate.version]
            contents: float = BaseDetector.__compare_contents(candidate.document, reskin)
            rank: tuple[int, int, float] = (equal, votes[candidate.version], contents)
            BaseDetector.log.debug(
                f"'{path}': version '{candidate.version}' has {equal} of {count} equal "
                f"script(s) and {contents:.0%} equal contents."
            )
            if best is None or rank >= best_rank:
                best_rank = rank
                best = BaseDetector.Detection(
                    version=candidate.version,
                    document=candidate.document,
                    score=equal / count if count else contents,
                )

        if best is None:
            raise ValueError(f"No old versions to compare '{path}' with.")

        BaseDetector.log.info(
            f"'{path}' is based on version '{best.version}' ({best.score:.0%} equal)."
        )

        return best

    @staticmethod
    def __count_equal_scripts(
        reskin: SwfDocument, candidates: list["BaseDetector.Candidate"]
    ) -> dict[str, tuple[int, int]]:
        """
        Args:
            reskin (SwfDocument): The reskin's file.
            candidates (list[BaseDetector.Candidate]): Versions of the file.

        Returns:
            dict[str, tuple[int, int]]: Versions mapped to the number of their class
                scripts the reskin has unchanged and to the number of all of them.
        """

        reskin_scripts: dict[str, str] = ScriptSignature.compute(reskin)
        counts: dict[str, tuple[int, int]] = {}
        for candidate in candidates:
            scripts: dict[str, str] = ScriptSignature.compute(candidate.document)
            counts[candidate.version] = (
                sum(
                    1
                    for name, script_hash in scripts.items()
                    if reskin_scripts.get(name) == script_hash
                ),
                len(scripts),
            )

        return counts

    @staticmethod
    def __compare_contents(base: SwfDocument, reskin: SwfDocument) -> float:
        """
        Args:
            base (SwfDocument): A version of the file.
            reskin (SwfDocument): The reskin's file.

        Returns:
            float: Share of the version's definitions the reskin has with equal content.
        """

        contents: Counter[bytes] = Counter(
            base.get_content(character_id) for character_id in base.definition_order
        )
        reskin_contents: Counter[bytes] = Counter(
            reskin.get_content(character_id) for character_id in reskin.definition_order
        )

        return (contents & reskin_contents).total() / max(contents.total(), 1)
