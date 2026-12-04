"""
Copyright (c) Modding Forge
"""

from enum import StrEnum


class MatchMode(StrEnum):
    """
    Relation between two SWF files whose characters are matched.
    """

    SeparateBuilds = "separate_builds"
    """
    Both files were built separately, for example two versions built by the mod author.
    Character ids carry no meaning across them: Flash renumbers characters on every
    build.
    """

    SameLineage = "same_lineage"
    """
    The second file was edited from the first one in FFDec, like a reskin of the first
    file. FFDec keeps the character ids and appends new characters, so equal ids of
    equal types identify the same character.
    """
