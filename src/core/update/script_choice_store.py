"""
Copyright (c) Modding Forge
"""

import logging
from pathlib import Path

from pydantic import TypeAdapter, ValidationError


class ScriptChoiceStore:
    """
    Remembers how the user decided conflicts in scripts, so that the same question is
    not asked again.
    """

    FILE_NAME: str = "script_choices.json"
    """Name of the file in the data folder."""

    log: logging.Logger = logging.getLogger("ScriptChoiceStore")

    __ADAPTER: TypeAdapter[dict[str, str]] = TypeAdapter(dict[str, str])

    __path: Path
    __choices: dict[str, str]

    def __init__(self, path: Path) -> None:
        """
        Args:
            path (Path): File with the decisions; created with the first one.
        """

        self.__path = path
        self.__choices = {}
        if path.is_file():
            try:
                self.__choices = ScriptChoiceStore.__ADAPTER.validate_json(
                    path.read_bytes()
                )
            except (OSError, ValidationError) as error:
                self.log.warning(f"Failed to read '{path}': {error}")

    @property
    def choices(self) -> dict[str, str]:
        """Keys of conflicts mapped to the code the user decided for."""

        return dict(self.__choices)

    def add(self, key: str, code: str) -> None:
        """
        Remembers a decision.

        Args:
            key (str): Key of the conflict.
            code (str): Code the user decided for.
        """

        self.__choices[key] = code
        self.__save()

    def remove(self, key: str) -> None:
        """
        Forgets a decision, so that the conflict is open again.

        Args:
            key (str): Key of the conflict.
        """

        if self.__choices.pop(key, None) is not None:
            self.__save()

    def __save(self) -> None:
        """
        Writes the decisions into the file.
        """

        self.__path.parent.mkdir(parents=True, exist_ok=True)
        self.__path.write_bytes(
            ScriptChoiceStore.__ADAPTER.dump_json(self.__choices, indent=4)
        )
