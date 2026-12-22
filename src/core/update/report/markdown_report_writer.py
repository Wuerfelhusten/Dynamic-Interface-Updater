"""
Copyright (c) Modding Forge
"""

from typing import Optional

from core.update.change_formatter import ChangeFormatter
from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.merge.merge_decision import MergeDecision

from .file_report import FileReport
from .report_texts import ReportTexts
from .script_report import ScriptReport
from .update_report import UpdateReport


class MarkdownReportWriter:
    """
    Writes the report of an update as Markdown.
    """

    @staticmethod
    def render(report: UpdateReport) -> str:
        """
        Args:
            report (UpdateReport): The report.

        Returns:
            str: The report as Markdown.
        """

        lines: list[str] = [
            f"# {report.mod_name}: reskin update to {report.target_version}",
            "",
            f"Update from version(s) {', '.join(report.source_versions)}, applied "
            f"with Dynamic Interface Updater {report.tool_version}. "
            f"{report.conflict_count} conflict(s), {report.problem_count} problem(s).",
            "",
            f"**{ReportTexts.describe_verdict(report)}**",
            "",
            *(f"- {check}" for check in ReportTexts.list_checks(report)),
            "",
            "| File | Result | Based on | Applied | Conflicts | Problems |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for file in report.files:
            lines.append(
                f"| `{file.path}` | {ReportTexts.STATUSES[file.status]} | "
                f"{file.base_version or '–'} | {file.written_count} | "
                f"{len(file.conflicts)} | {ReportTexts.count_problems(file)} |"
            )

        for file in report.files:
            lines += ["", *MarkdownReportWriter.__render_file(file)]

        return "\n".join(lines) + "\n"

    @staticmethod
    def __render_file(file: FileReport) -> list[str]:
        """
        Args:
            file (FileReport): A file's section.

        Returns:
            list[str]: Lines of the section.
        """

        lines: list[str] = [f"## `{file.path}`", "", ReportTexts.describe_result(file)]
        warning: Optional[str] = ReportTexts.describe_base_warning(file)
        if warning is not None:
            lines += ["", f"> **Warning:** {warning}"]
        if file.error is not None:
            lines += ["", f"> **Error:** {file.error}"]
        if file.reskin_changes or file.already_present:
            lines += [
                "",
                f"{file.reskin_changes} own change(s) of the reskin kept; "
                f"{file.already_present} change(s) of the update were already present.",
            ]

        lines += MarkdownReportWriter.__section(
            "Conflicts",
            [MarkdownReportWriter.__render_conflict(d) for d in file.conflicts],
            ReportTexts.CONFLICT_HINT,
        )
        lines += MarkdownReportWriter.__section(
            "New parts to restyle",
            [f"- `{item.label}` ({item.type})" for item in file.restyle],
            ReportTexts.RESTYLE_HINT,
        )
        lines += MarkdownReportWriter.__section(
            "Applied changes",
            [
                MarkdownReportWriter.__render_change(change, last_frame)
                for change, last_frame in ChangeFormatter.group_frames(file.applied)
            ],
        )
        if file.scripts:
            lines += ["", f"### Scripts ({len(file.scripts)})"]
            for script in file.scripts:
                lines += MarkdownReportWriter.__render_script(script)
        lines += MarkdownReportWriter.__section(
            "Not written",
            [
                f"- `{failure.decision.label}` ({failure.decision.field}): "
                f"{failure.reason}"
                for failure in file.failures
            ],
        )
        lines += MarkdownReportWriter.__section(
            "Restored for the new version",
            [f"- `{kept.decision.label}`" for kept in file.kept],
            ReportTexts.KEPT_HINT,
        )
        lines += MarkdownReportWriter.__section(
            "Not verified",
            [f"- `{d.label}` ({d.field})" for d in file.unverified],
            "The check of the written file did not find these changes.",
        )
        lines += MarkdownReportWriter.__section(
            "Parts of the old version missing in the reskin",
            [f"- `{label}`" for label in file.unmatched_base],
            ReportTexts.UNMATCHED_HINT,
        )

        return lines

    @staticmethod
    def __section(title: str, items: list[str], hint: Optional[str] = None) -> list[str]:
        """
        Args:
            title (str): Title of the section.
            items (list[str]): List items; the section is left out without any.
            hint (Optional[str], optional): Explanation. Defaults to None.

        Returns:
            list[str]: Lines of the section.
        """

        if not items:
            return []

        lines: list[str] = ["", f"### {title} ({len(items)})", ""]
        if hint is not None:
            lines += [hint, ""]

        return lines + items

    @staticmethod
    def __render_conflict(decision: MergeDecision) -> str:
        """
        Args:
            decision (MergeDecision): A conflict.

        Returns:
            str: The conflict as list item.
        """

        values: str = ChangeFormatter.format_conflict(
            decision.field,
            decision.base,
            decision.update,
            decision.reskin,
            MarkdownReportWriter.__quote,
        )

        return (
            f"- `{decision.label}`, {decision.subject}: {values} → "
            f"**{ReportTexts.OUTCOMES[decision.outcome]}** (`{decision.conflict_id}`)"
        )

    @staticmethod
    def __render_change(change: ElementChange, last_frame: Optional[int]) -> str:
        """
        Args:
            change (ElementChange): An applied change.
            last_frame (Optional[int]): Last frame of a run of frames, if any.

        Returns:
            str: The change as list item.
        """

        line: str = (
            f"- {change.kind.capitalize()}: "
            f"`{ChangeFormatter.get_label(change, last_frame)}`"
        )
        if change.kind != ChangeKind.Changed:
            type_change = change.fields.get("type")
            return line if type_change is None else f"{line} ({type_change.after})"

        details: str = ChangeFormatter.format_fields(
            change.fields, MarkdownReportWriter.__quote
        )

        return f"{line}; {details}"

    @staticmethod
    def __render_script(script: ScriptReport) -> list[str]:
        """
        Args:
            script (ScriptReport): A script.

        Returns:
            list[str]: Lines with the script's diffs in collapsible blocks.
        """

        lines: list[str] = [
            "",
            f"#### `{script.label}`: {ReportTexts.OUTCOMES[script.outcome]}",
        ]
        for title, diff in (
            ("Changes of the update", script.update_diff),
            ("Changes of the reskin", script.reskin_diff),
        ):
            if diff:
                lines += [
                    "",
                    f"<details><summary>{title}</summary>",
                    "",
                    "```diff",
                    diff.rstrip("\n"),
                    "```",
                    "",
                    "</details>",
                ]

        return lines

    @staticmethod
    def __quote(value: str) -> str:
        """
        Args:
            value (str): A value.

        Returns:
            str: The value as Markdown code.
        """

        return f"`{value}`"
