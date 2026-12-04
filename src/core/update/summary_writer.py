"""
Copyright (c) Modding Forge
"""

from typing import Optional

from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange

from .change_formatter import ChangeFormatter
from .model.file_handling import FileHandling
from .model.update_file import UpdateFile
from .model.update_file_source import UpdateFileSource
from .model.update_package import UpdatePackage


class SummaryWriter:
    """
    Writes the summary of an update package (`SUMMARY.md`), readable without the tool:
    what changed from every old version of every file to the new version.
    """

    SECTIONS: list[tuple[str, list[ElementKind]]] = [
        ("Characters", [ElementKind.Character]),
        ("Texts", [ElementKind.Text]),
        (
            "Timelines",
            [ElementKind.Slot, ElementKind.FrameCount, ElementKind.FrameLabel],
        ),
        ("Scripts", [ElementKind.ClassScript, ElementKind.FrameScript]),
        (
            "File",
            [
                ElementKind.Attachment,
                ElementKind.Export,
                ElementKind.Import,
                ElementKind.Header,
            ],
        ),
    ]
    """Sections of the summary with the element kinds they list."""

    @staticmethod
    def render(package: UpdatePackage) -> str:
        """
        Writes the summary of a package.

        Args:
            package (UpdatePackage): The package.

        Returns:
            str: The summary as Markdown.
        """

        lines: list[str] = [
            f"# {package.mod_name}: update to {package.target_version}",
            "",
            f"Updates reskins of version(s) {', '.join(package.source_versions)}. "
            f"Created with Dynamic Interface Updater {package.tool_version}.",
        ]
        for update_file in package.files:
            lines += ["", *SummaryWriter.__render_file(update_file)]

        return "\n".join(lines) + "\n"

    @staticmethod
    def __render_file(update_file: UpdateFile) -> list[str]:
        """
        Args:
            update_file (UpdateFile): A file of the package.

        Returns:
            list[str]: Lines of the file's section.
        """

        lines: list[str] = [f"## `{update_file.path}`"]
        match update_file.handling:
            case FileHandling.Exclude:
                return lines + ["", "Excluded: reskins keep their version of this file."]
            case FileHandling.Replace:
                lines += [
                    "",
                    "Replaced: reskins get the new version of this file and restyle it.",
                ]
            case FileHandling.Merge:
                pass

        if update_file.is_new:
            return lines + ["", "New file."]

        if update_file.is_removed:
            return lines + ["", "Removed in the new version."]

        for source in update_file.sources:
            lines += ["", f"### From {source.version}", ""]
            lines += SummaryWriter.__render_source(source)

        return lines

    @staticmethod
    def __render_source(source: UpdateFileSource) -> list[str]:
        """
        Args:
            source (UpdateFileSource): An old version of a file.

        Returns:
            list[str]: Lines listing the changes from it to the new version.
        """

        if source.identical:
            return ["Unchanged."]

        if not source.changes:
            return ["No changes found (the files differ only in encoding)."]

        lines: list[str] = []
        if source.mapping is not None and source.mapping.unmatched_source:
            lines += [
                f"{len(source.mapping.unmatched_source)} character(s) of this version "
                "have no counterpart in the new version.",
                "",
            ]

        script_paths: dict[str, str] = {
            script.label: script.diff_path for script in source.scripts
        }
        for title, kinds in SummaryWriter.SECTIONS:
            changes: list[ElementChange] = [
                change for change in source.changes if change.key.kind in kinds
            ]
            if not changes:
                continue

            lines += [f"#### {title} ({len(changes)})", ""]
            for change, last_frame in ChangeFormatter.group_frames(changes):
                lines.append(
                    SummaryWriter.__render_change(
                        change, last_frame, script_paths.get(change.label)
                    )
                )
            lines.append("")

        return lines[:-1] if lines and not lines[-1] else lines

    @staticmethod
    def __render_change(
        change: ElementChange, last_frame: Optional[int], script_path: Optional[str]
    ) -> str:
        """
        Args:
            change (ElementChange): A change.
            last_frame (Optional[int]):
                Last frame of a run of equal slot changes in consecutive frames, if any.
            script_path (Optional[str]): Path of the script's diff in the package.

        Returns:
            str: The change as list item.
        """

        label: str = ChangeFormatter.get_label(change, last_frame)

        line: str = f"- {change.kind.capitalize()}: `{label}`"
        if script_path is not None:
            return f"{line}, see `{script_path}`"

        if change.kind != ChangeKind.Changed or change.key.kind == ElementKind.Character:
            type_change: Optional[FieldChange] = change.fields.get("type")
            if type_change is not None:
                return f"{line} ({type_change.after or type_change.before})"

            return line

        details: str = ChangeFormatter.format_fields(change.fields, SummaryWriter.quote)

        return f"{line}; {details}"

    @staticmethod
    def quote(value: str) -> str:
        """
        Args:
            value (str): A value.

        Returns:
            str: The value as Markdown code.
        """

        return f"`{value}`"
