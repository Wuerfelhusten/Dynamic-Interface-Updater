"""
Copyright (c) Modding Forge
"""

import re
from typing import ClassVar

from pydantic import BaseModel


class ScriptVersion(BaseModel, frozen=True):
    """
    One version of a script, split into its members: the functions and variables of a
    class, or the whole code of other scripts.
    """

    WHOLE_SCRIPT: ClassVar[str] = "script"
    """Name of the only member of scripts that are no classes."""

    HEADER: ClassVar[str] = "class"
    """Name of the member with the declaration of the class."""

    sources: dict[str, str]
    """Names of the members mapped to their source code, in the order of the script."""

    normalized: dict[str, str]
    """Names of the members mapped to their normalized source code, for comparisons."""

    @classmethod
    def create(cls, source: str, normalized: str) -> "ScriptVersion":
        """
        Splits a script into its members.

        Args:
            source (str): Decompiled source code.
            normalized (str): The same code, normalized by the compiler.

        Returns:
            ScriptVersion: The version.
        """

        source_members: dict[str, str] = cls.split(source)
        normalized_members: dict[str, str] = cls.split(normalized)
        if set(source_members) != set(normalized_members):
            source_members = normalized_members

        return cls(sources=source_members, normalized=normalized_members)

    @staticmethod
    def split(source: str) -> dict[str, str]:
        """
        Splits decompiled source code of a class into its members.

        Args:
            source (str): The source code.

        Returns:
            dict[str, str]:
                Names of the members mapped to their code, without the closing brace of
                the class; a single member if the code is no class.
        """

        whole: dict[str, str] = {ScriptVersion.WHOLE_SCRIPT: source}
        lines: list[str] = source.strip().splitlines()
        if (
            len(lines) < 3
            or not re.match(r"(\w+ )*class ", lines[0])
            or lines[1] != "{"
            or lines[-1] != "}"
        ):
            return whole

        members: dict[str, str] = {ScriptVersion.HEADER: "\n".join(lines[:2])}
        name: str = ""
        current: list[str] = []
        for line in lines[2:-1]:
            if not current:
                # FFDec indents members by three spaces.
                declaration = re.match(
                    r" {3}((?:\w+ )*(?:var [\w$§]+|function [^(]+))", line
                )
                if declaration is None:
                    return whole
                name = declaration[1]

            current.append(line)
            is_function: bool = "function " in name
            if line == "   }" if is_function else line.endswith(";"):
                if name in members:
                    return whole
                members[name] = "\n".join(current)
                current = []

        return whole if current else members

    @staticmethod
    def has_equal_code(first: dict[str, str], second: dict[str, str]) -> bool:
        """
        Compares normalized members. Variables without a value are ignored: the
        decompiler adds and omits their declarations by how the class uses them.

        Args:
            first (dict[str, str]): Names of the members mapped to their code.
            second (dict[str, str]): Names of other members mapped to their code.

        Returns:
            bool: Whether both have the same functions and values.
        """

        first_code, second_code = (
            {name: code for name, code in members.items() if code.strip() != f"{name};"}
            for members in (first, second)
        )

        return first_code == second_code

    @staticmethod
    def join(members: dict[str, str]) -> str:
        """
        Args:
            members (dict[str, str]): Names of the members mapped to their code.

        Returns:
            str: Source code of the script.
        """

        if ScriptVersion.HEADER not in members:
            return "\n".join(members.values())

        return "\n".join([*members.values(), "}"])
