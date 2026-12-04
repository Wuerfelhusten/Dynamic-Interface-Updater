"""
Copyright (c) Modding Forge
"""

from typing import Optional

from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange

from .model.update_file import UpdateFile
from .model.update_file_source import UpdateFileSource
from .model.update_package import UpdatePackage


class SummaryWriter:
    """
    Writes the summary of an update package (`SUMMARY.md`), readable without the tool:
    what changed from every old version of every file to the new version.
    """

    MAX_VALUE_LENGTH: int = 80
    """Length after which values are shortened."""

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
            f"Created with Dynamic Interface Patcher {package.tool_version}.",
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
            for change, last_frame in SummaryWriter.__group_frames(changes):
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

        label: str = change.label
        if last_frame is not None and change.key.frame is not None:
            label = label.replace(
                f" frame {change.key.frame} ",
                f" frames {change.key.frame}–{last_frame} ",
                1,
            )

        line: str = f"- {change.kind.capitalize()}: `{label}`"
        if script_path is not None:
            return f"{line}, see `{script_path}`"

        if change.kind != ChangeKind.Changed or change.key.kind == ElementKind.Character:
            type_change: Optional[FieldChange] = change.fields.get("type")
            if type_change is not None:
                return f"{line} ({type_change.after or type_change.before})"

            return line

        details: list[str] = [
            SummaryWriter.__render_field(name, field.before, field.after)
            for name, field in change.fields.items()
        ]

        return f"{line}; {'; '.join(details)}"

    @staticmethod
    def __render_field(name: str, before: Optional[str], after: Optional[str]) -> str:
        """
        Writes the change of a field; for structured values like matrices only their
        parts that differ.

        Args:
            name (str): Name of the field.
            before (Optional[str]): Value in the old version, None if missing.
            after (Optional[str]): Value in the new version, None if missing.

        Returns:
            str: The change, for example `matrix: scaleX 1.0 → 1.08`.
        """

        before_parts: Optional[dict[str, str]] = SummaryWriter.__split_structure(before)
        after_parts: Optional[dict[str, str]] = SummaryWriter.__split_structure(after)
        if before_parts is None or after_parts is None:
            return (
                f"{name}: {SummaryWriter.__shorten(before)} → "
                f"{SummaryWriter.__shorten(after)}"
            )

        parts: list[str] = [
            f"{part} {SummaryWriter.__shorten(before_parts.get(part))} → "
            f"{SummaryWriter.__shorten(after_parts.get(part))}"
            for part in sorted(set(before_parts) | set(after_parts))
            if before_parts.get(part) != after_parts.get(part)
        ]

        return f"{name}: {', '.join(parts)}"

    @staticmethod
    def __split_structure(value: Optional[str]) -> Optional[dict[str, str]]:
        """
        Splits a formatted object like `MATRIX(scaleX=1.0,translateX=20)` into its
        fields.

        Args:
            value (Optional[str]): A formatted value, None if missing.

        Returns:
            Optional[dict[str, str]]:
                Names of the fields mapped to their values; None if the value is no
                formatted object.
        """

        if value is None or not value.endswith(")") or "(" not in value:
            return None

        body: str = value[value.index("(") + 1 : -1]
        parts: dict[str, str] = {}
        nesting: int = 0
        start: int = 0
        for index, character in enumerate(body + ","):
            if character in "([":
                nesting += 1
            elif character in ")]":
                nesting -= 1
            elif character == "," and nesting == 0:
                name, separator, part = body[start:index].partition("=")
                if not separator:
                    return None

                parts[name] = part
                start = index + 1

        return parts

    @staticmethod
    def __group_frames(
        changes: list[ElementChange],
    ) -> list[tuple[ElementChange, Optional[int]]]:
        """
        Groups equal slot changes of consecutive frames, which a placement that lasts
        several frames produces.

        Args:
            changes (list[ElementChange]): Changes in the order of their keys.

        Returns:
            list[tuple[ElementChange, Optional[int]]]:
                First change of every group with the last frame of the group, or None
                for single changes.
        """

        groups: list[tuple[ElementChange, Optional[int]]] = []
        open_groups: dict[tuple[str, ...], int] = {}
        for change in changes:
            if change.key.kind != ElementKind.Slot or change.key.frame is None:
                groups.append((change, None))
                continue

            # Slot changes of other depths lie between the frames of a run.
            group_key: tuple[str, ...] = (
                str(change.key.character_id),
                str(change.key.depth),
                change.kind,
                *(f"{name}={field}" for name, field in sorted(change.fields.items())),
            )
            index: Optional[int] = open_groups.get(group_key)
            if index is not None:
                first, last_frame = groups[index]
                if change.key.frame == (last_frame or first.key.frame or 0) + 1:
                    groups[index] = (first, change.key.frame)
                    continue

            open_groups[group_key] = len(groups)
            groups.append((change, None))

        return groups

    @staticmethod
    def __shorten(value: Optional[str]) -> str:
        """
        Args:
            value (Optional[str]): A value, None if missing.

        Returns:
            str: The value in backticks, shortened if long; `–` if missing.
        """

        if value is None:
            return "–"

        if len(value) > SummaryWriter.MAX_VALUE_LENGTH:
            value = value[: SummaryWriter.MAX_VALUE_LENGTH - 1] + "…"

        return f"`{value}`"
