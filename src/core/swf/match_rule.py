"""
Copyright (c) Modding Forge
"""

from enum import StrEnum


class MatchRule(StrEnum):
    """
    Rule that matched two characters, from the strongest to the weakest evidence.
    """

    SameId = "same_id"
    """Equal id and type; only used for files of the same lineage."""

    Name = "name"
    """Equal export (linkage) or import name."""

    Order = "order"
    """
    Same place in the order of the definitions, with equal kinds and names; only used
    for files of the same lineage.
    """

    LeafContent = "leaf_content"
    """Equal content of a character without references, unique in both files."""

    InstanceName = "instance_name"
    """Placed under the same instance name in matched timelines."""

    Slot = "slot"
    """Placed at the same frame and depth in matched timelines."""

    Fingerprint = "fingerprint"
    """
    Equal content after mapping its references, unique among the unmatched characters.
    """
