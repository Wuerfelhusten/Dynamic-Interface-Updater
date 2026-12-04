"""
Copyright (c) Modding Forge
"""

from collections import deque
from typing import Optional

from core.swf.swf_document import SwfDocument


class ElementLabeler:
    """
    Names characters readably for reports: by their export name, otherwise by the
    shortest path of instance names that leads to them, otherwise by type and id.
    """

    ROOT_LABEL: str = "root"
    """Label of the root timeline."""

    __document: SwfDocument
    __labels: Optional[dict[int, str]]

    def __init__(self, document: SwfDocument) -> None:
        """
        Args:
            document (SwfDocument): File whose characters are named.
        """

        self.__document = document
        self.__labels = None

    def get_label(self, character_id: int) -> str:
        """
        Gets the readable name of a character.

        Args:
            character_id (int): Id of the character.

        Returns:
            str: The name, for example `Menu`, `menu.panel` or `DefineShape #12`.
        """

        if character_id == SwfDocument.ROOT_ID:
            return ElementLabeler.ROOT_LABEL

        if self.__labels is None:
            self.__labels = self.__collect_labels()

        label: Optional[str] = self.__labels.get(character_id)
        if label is not None:
            return label

        try:
            return f"{self.__document.get_type(character_id)} #{character_id}"
        except KeyError:
            return f"#{character_id}"

    def __collect_labels(self) -> dict[int, str]:
        """
        Collects the export names and the instance paths of the characters, searching
        the timelines breadth-first from the root and the exported sprites.

        Returns:
            dict[int, str]: Ids of the characters mapped to their labels.
        """

        labels: dict[int, str] = {}
        pending: deque[tuple[int, str]] = deque([(SwfDocument.ROOT_ID, "")])
        for name, character_id in sorted(self.__document.exports.items()):
            labels.setdefault(character_id, name)
            pending.append((character_id, f"{name}."))

        visited: set[int] = set()
        while pending:
            timeline_id, prefix = pending.popleft()
            if timeline_id in visited or not self.__is_defined_timeline(timeline_id):
                continue

            visited.add(timeline_id)
            for placement in self.__document.get_placements(timeline_id):
                if placement.instance_name is None:
                    continue

                path: str = f"{prefix}{placement.instance_name}"
                labels.setdefault(placement.character_id, path)
                pending.append((placement.character_id, f"{path}."))

        self.__label_unnamed_children(labels)

        return labels

    def __label_unnamed_children(self, labels: dict[int, str]) -> None:
        """
        Names characters without an instance path by their place in a named timeline,
        for example `Menu.panel[depth 3]`, until no further character can be named.

        Args:
            labels (dict[int, str]): Labels found so far; extended in place.
        """

        found: bool = True
        while found:
            found = False
            timelines: list[tuple[int, str]] = [
                (SwfDocument.ROOT_ID, ElementLabeler.ROOT_LABEL)
            ] + sorted(labels.items())
            for timeline_id, timeline_label in timelines:
                if not self.__is_defined_timeline(timeline_id):
                    continue

                for placement in self.__document.get_placements(timeline_id):
                    if placement.character_id not in labels:
                        labels[placement.character_id] = (
                            f"{timeline_label}[depth {placement.depth}]"
                        )
                        found = True

    def __is_defined_timeline(self, character_id: int) -> bool:
        """
        Args:
            character_id (int): Id of a character.

        Returns:
            bool: Whether the character is the root or a sprite defined in the file.
        """

        return character_id == SwfDocument.ROOT_ID or (
            self.__document.has_definition(character_id)
            and self.__document.is_timeline(character_id)
        )
