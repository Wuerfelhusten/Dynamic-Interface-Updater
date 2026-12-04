"""
Copyright (c) Modding Forge
"""

from enum import StrEnum


class ElementKind(StrEnum):
    """
    Kind of an element of an SWF file that is compared and merged on its own.
    """

    Character = "character"
    """
    Definition of a character that is compared as a whole (shapes, bitmaps, fonts …);
    also used for added and removed characters of any type.
    """

    Text = "text"
    """Properties of a text field (`DefineEditText`), compared one by one."""

    Slot = "slot"
    """
    State of a depth of a timeline in a frame: placed character, matrix, color
    transform, name, filters …
    """

    FrameCount = "frame_count"
    """Number of frames of a timeline."""

    FrameLabel = "frame_label"
    """Labels of a frame of a timeline."""

    FrameScript = "frame_script"
    """Script of a frame of a timeline (`DoAction`)."""

    ClassScript = "class_script"
    """Script that defines and registers an ActionScript 2 class (`DoInitAction`)."""

    Attachment = "attachment"
    """Tag that adds properties to a character, for example its scaling grid."""

    Export = "export"
    """Export (linkage) name of a character."""

    Import = "import"
    """Character imported from another file."""

    Header = "header"
    """Property of the file: version, frame rate, stage size or background."""
