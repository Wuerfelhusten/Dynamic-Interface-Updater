"""
Copyright (c) Modding Forge
"""

from collections.abc import Callable
from typing import Optional, cast

from core.update.element.element_change import ElementChange
from core.update.element.element_kind import ElementKind
from core.update.element.field_change import FieldChange


class ChangeFormatter:
    """
    Formats changes readably for summaries and reports: runs of equal slot changes in
    consecutive frames are grouped, and of structured values like matrices only the
    differing parts are shown.
    """

    MAX_VALUE_LENGTH: int = 80
    """Length after which values are shortened."""

    MISSING: str = "–"
    """Text of missing values."""

    HASHED_FIELDS: dict[str, str] = {"content": "replaced", "bytecode": "changed"}
    """Fields compared by hashes, with the text that describes their change."""

    @staticmethod
    def group_frames(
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
                str(change.key.name),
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
    def get_label(change: ElementChange, last_frame: Optional[int]) -> str:
        """
        Args:
            change (ElementChange): First change of a group.
            last_frame (Optional[int]): Last frame of the group, if it spans frames.

        Returns:
            str: Label of the group, for example `menu frames 1–3 depth 2`.
        """

        if last_frame is None or change.key.frame is None:
            return change.label

        frames: str = f" frames {change.key.frame}–{last_frame} "

        return change.label.replace(f" frame {change.key.frame} ", frames, 1)

    @staticmethod
    def format_fields(
        fields: dict[str, FieldChange], quote: Callable[[str], str]
    ) -> str:
        """
        Args:
            fields (dict[str, FieldChange]): Changed fields.
            quote (Callable[[str], str]): Marks up values, for example as code.

        Returns:
            str: The changes, for example `matrix: translateX 0 → 40; name: a → b`.
        """

        return "; ".join(
            ChangeFormatter.format_field(name, field.before, field.after, quote)
            for name, field in fields.items()
        )

    @staticmethod
    def format_field(
        name: str,
        before: Optional[str],
        after: Optional[str],
        quote: Callable[[str], str],
    ) -> str:
        """
        Formats the change of a field; for structured values only their differing
        parts.

        Args:
            name (str): Name of the field.
            before (Optional[str]): Old value, None if missing.
            after (Optional[str]): New value, None if missing.
            quote (Callable[[str], str]): Marks up values, for example as code.

        Returns:
            str: The change, for example `matrix: scaleX 1.0 → 1.08`.
        """

        if name in ChangeFormatter.HASHED_FIELDS:
            return f"{name} {ChangeFormatter.HASHED_FIELDS[name]}"

        before_parts: Optional[dict[str, str]] = ChangeFormatter.split_structure(before)
        after_parts: Optional[dict[str, str]] = ChangeFormatter.split_structure(after)
        if before_parts is None or after_parts is None:
            return (
                f"{name}: {ChangeFormatter.format_value(before, quote)} → "
                f"{ChangeFormatter.format_value(after, quote)}"
            )

        parts: list[str] = [
            f"{part} {ChangeFormatter.format_value(before_parts.get(part), quote)} → "
            f"{ChangeFormatter.format_value(after_parts.get(part), quote)}"
            for part in sorted(set(before_parts) | set(after_parts))
            if before_parts.get(part) != after_parts.get(part)
        ]

        return f"{name}: {', '.join(parts)}"

    @staticmethod
    def format_conflict(
        name: str,
        base: Optional[str],
        update: Optional[str],
        reskin: Optional[str],
        quote: Callable[[str], str],
    ) -> str:
        """
        Formats the values of a conflicting field; for structured values only the
        parts that update or reskin changed.

        Args:
            name (str): Name of the field.
            base (Optional[str]): Value of the old version, None if missing.
            update (Optional[str]): Value of the new version, None if missing.
            reskin (Optional[str]): Value of the reskin, None if missing.
            quote (Callable[[str], str]): Marks up values, for example as code.

        Returns:
            str: The values, for example `translateX: old 0, update 40, reskin 20`.
        """

        if name in ChangeFormatter.HASHED_FIELDS:
            return f"{ChangeFormatter.HASHED_FIELDS[name]} by both"

        structures: list[Optional[dict[str, str]]] = [
            ChangeFormatter.split_structure(value) for value in (base, update, reskin)
        ]
        if any(structure is None for structure in structures):
            return (
                f"old {ChangeFormatter.format_value(base, quote)}, update "
                f"{ChangeFormatter.format_value(update, quote)}, reskin "
                f"{ChangeFormatter.format_value(reskin, quote)}"
            )

        base_parts, update_parts, reskin_parts = (
            cast(dict[str, str], structure) for structure in structures
        )
        names: list[str] = sorted(
            name
            for name in set(base_parts) | set(update_parts) | set(reskin_parts)
            if update_parts.get(name) != base_parts.get(name)
            or reskin_parts.get(name) != base_parts.get(name)
        )

        return "; ".join(
            f"{name}: old {ChangeFormatter.format_value(base_parts.get(name), quote)}, "
            f"update {ChangeFormatter.format_value(update_parts.get(name), quote)}, "
            f"reskin {ChangeFormatter.format_value(reskin_parts.get(name), quote)}"
            for name in names
        )

    @staticmethod
    def format_value(value: Optional[str], quote: Callable[[str], str]) -> str:
        """
        Args:
            value (Optional[str]): A value, None if missing.
            quote (Callable[[str], str]): Marks up the value, for example as code.

        Returns:
            str: The marked up value, shortened if long; `MISSING` if missing.
        """

        if value is None:
            return ChangeFormatter.MISSING

        if len(value) > ChangeFormatter.MAX_VALUE_LENGTH:
            value = value[: ChangeFormatter.MAX_VALUE_LENGTH - 1] + "…"

        return quote(value)

    @staticmethod
    def split_structure(value: Optional[str]) -> Optional[dict[str, str]]:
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
