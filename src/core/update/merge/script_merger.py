"""
Copyright (c) Modding Forge
"""

import difflib
import re
from typing import Optional

from .conflict_choice import ConflictChoice
from .script_conflict import ScriptConflict
from .script_merge import ScriptMerge
from .script_version import ScriptVersion


class ScriptMerger:
    """
    Merges a script changed by the update and the reskin member by member. Functions
    both changed are merged line by line if they changed different lines; otherwise the
    whole function is a conflict, so that no mixed code is created.
    """

    LOCAL_PATTERN: re.Pattern[str] = re.compile(r"\b_loc\d+_")
    """Names the decompiler gives to local variables, counted by function."""

    @staticmethod
    def merge(
        base: ScriptVersion,
        update: ScriptVersion,
        reskin: ScriptVersion,
        choice: ConflictChoice,
        choices: Optional[dict[str, str]] = None,
    ) -> ScriptMerge:
        """
        Merges the three versions of a script.

        Args:
            base (ScriptVersion): The old version.
            update (ScriptVersion): The new version.
            reskin (ScriptVersion): The reskin's version.
            choice (ConflictChoice): Side that wins undecided conflicts.
            choices (Optional[dict[str, str]], optional):
                Keys of decided conflicts mapped to their code. Defaults to None.

        Returns:
            ScriptMerge: The merged script.
        """

        sources: dict[str, str] = {}
        normalized: dict[str, str] = {}
        conflicts: list[ScriptConflict] = []
        for name in ScriptMerger.__order_members(update, reskin):
            base_code: Optional[str] = base.normalized.get(name)
            update_code: Optional[str] = update.normalized.get(name)
            reskin_code: Optional[str] = reskin.normalized.get(name)

            side: ScriptVersion = reskin
            if reskin_code == base_code:
                side = update
            elif update_code not in (base_code, reskin_code):
                merged: Optional[str] = None
                if base_code and update_code and reskin_code:
                    merged = ScriptMerger.__merge_lines(
                        base_code, update_code, reskin_code
                    )
                if merged is not None:
                    sources[name] = merged
                    normalized[name] = merged
                    continue

                conflict: ScriptConflict = ScriptMerger.__create_conflict(
                    name, base, update, reskin, choices or {}
                )
                conflicts.append(conflict)
                if conflict.choice is not None:
                    if conflict.choice.strip():
                        sources[name] = conflict.choice
                    if conflict.choice == conflict.update:
                        side = update
                    elif conflict.choice != conflict.reskin:
                        continue
                elif choice == ConflictChoice.Update:
                    side = update

            if name in side.normalized:
                sources[name] = side.sources[name]
                normalized[name] = side.normalized[name]

        return ScriptMerge(
            source=ScriptVersion.join(sources),
            normalized=normalized,
            conflicts=conflicts,
        )

    @staticmethod
    def __create_conflict(
        name: str,
        base: ScriptVersion,
        update: ScriptVersion,
        reskin: ScriptVersion,
        choices: dict[str, str],
    ) -> ScriptConflict:
        """
        Args:
            name (str): Name of a member.
            base (ScriptVersion): The old version.
            update (ScriptVersion): The new version.
            reskin (ScriptVersion): The reskin's version.
            choices (dict[str, str]): Keys of decided conflicts mapped to their code.

        Returns:
            ScriptConflict: The conflict, with the user's decision if there is one.
        """

        conflict = ScriptConflict(
            name=name,
            base=base.sources.get(name, ""),
            update=update.sources.get(name, ""),
            reskin=reskin.sources.get(name, ""),
        )

        return conflict.model_copy(update={"choice": choices.get(conflict.key)})

    @staticmethod
    def __order_members(update: ScriptVersion, reskin: ScriptVersion) -> list[str]:
        """
        Args:
            update (ScriptVersion): The new version.
            reskin (ScriptVersion): The reskin's version.

        Returns:
            list[str]: Members of both in the reskin's order; members only in the new
                version follow the member they follow there.
        """

        names: list[str] = list(reskin.normalized)
        previous: Optional[str] = None
        for name in update.normalized:
            if name not in reskin.normalized:
                names.insert(0 if previous is None else names.index(previous) + 1, name)
            previous = name

        return names

    @staticmethod
    def __merge_lines(base: str, update: str, reskin: str) -> Optional[str]:
        """
        Merges code line by line.

        Args:
            base (str): Code of the old version.
            update (str): Code of the new version.
            reskin (str): Code of the reskin.

        Returns:
            Optional[str]: The merged code, None if both changed the same lines
                differently or use different local variables.
        """

        # The decompiler numbers local variables, so an added or removed one gives
        # others a new name; lines of both sides would then mean different variables.
        if (
            len(
                {
                    frozenset(ScriptMerger.LOCAL_PATTERN.findall(code))
                    for code in (base, update, reskin)
                }
            )
            > 1
        ):
            return None

        base_lines: list[str] = base.splitlines()
        edits: list[tuple[int, int, list[str]]] = ScriptMerger.__get_edits(
            base_lines, update.splitlines()
        )
        for edit in ScriptMerger.__get_edits(base_lines, reskin.splitlines()):
            if edit not in edits:
                edits.append(edit)
        edits.sort(key=lambda edit: edit[:2])

        merged: list[str] = []
        position: int = 0
        previous: Optional[tuple[int, int, list[str]]] = None
        for edit in edits:
            start, end, lines = edit
            if previous is not None and (
                start < position
                or (start == position and not ScriptMerger.__is_ordered(previous, edit))
            ):
                return None
            previous = edit
            merged += base_lines[position:start] + lines
            position = end

        return "\n".join(merged + base_lines[position:])

    @staticmethod
    def __is_ordered(
        previous: tuple[int, int, list[str]], edit: tuple[int, int, list[str]]
    ) -> bool:
        """
        Args:
            previous (tuple[int, int, list[str]]): An edit.
            edit (tuple[int, int, list[str]]): The edit right after it.

        Returns:
            bool:
                `True` if the order of their lines is definite: both replace lines, or
                one inserts lines next to lines the other only changed in place.
        """

        insertions: int = sum(start == end for start, end, _ in (previous, edit))
        if insertions == 0:
            return True

        return insertions == 1 and all(
            start == end or len(lines) == end - start
            for start, end, lines in (previous, edit)
        )

    @staticmethod
    def __get_edits(
        base_lines: list[str], lines: list[str]
    ) -> list[tuple[int, int, list[str]]]:
        """
        Args:
            base_lines (list[str]): Lines of the old version.
            lines (list[str]): Lines of a changed version.

        Returns:
            list[tuple[int, int, list[str]]]:
                Start and end of the replaced lines with their replacements.
        """

        return [
            (start, end, lines[new_start:new_end])
            for tag, start, end, new_start, new_end in difflib.SequenceMatcher(
                None, base_lines, lines, autojunk=False
            ).get_opcodes()
            if tag != "equal"
        ]
