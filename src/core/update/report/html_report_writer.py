"""
Copyright (c) Modding Forge
"""

from html import escape
from typing import Optional

from core.update.change_formatter import ChangeFormatter
from core.update.element.change_kind import ChangeKind
from core.update.element.element_change import ElementChange
from core.update.merge.merge_decision import MergeDecision

from .file_report import FileReport
from .report_texts import ReportTexts
from .script_report import ScriptReport
from .update_report import UpdateReport


class HtmlReportWriter:
    """
    Writes the report of an update as a self-contained HTML page.
    """

    STYLE: str = """
:root { color-scheme: dark; --accent: #22e0a1; --accent-soft: rgba(34, 224, 161, .12);
        --text: #e4ebe8; --muted: #95a39d; --line: #2b3330; --panel: #1a201e;
        --code: #232b28; }
body { font-family: "Segoe UI", system-ui, sans-serif; margin: 2rem auto;
       max-width: 72rem; padding: 0 1.2rem 3rem; line-height: 1.5; color: var(--text);
       background: #121615; }
h1 { font-size: 1.65rem; color: var(--accent); margin-bottom: .3rem; }
h2 { margin-top: 2.6rem; padding-bottom: .3rem; border-bottom: 1px solid var(--line); }
h3 { color: var(--accent); font-size: 1.05rem; margin-top: 1.6rem; }
h4 { margin-bottom: .4rem; }
a { color: var(--accent); }
code { background: var(--code); color: #c9f7e7; padding: .05rem .3rem;
       border-radius: 4px; font-size: .9em; }
table { border-collapse: collapse; margin-top: 1rem; width: 100%; }
td, th { border: 1px solid var(--line); padding: .4rem .7rem; text-align: left; }
th { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
td { background: var(--panel); }
ul { padding-left: 1.3rem; } li { margin: .15rem 0; }
strong { color: var(--accent); }
.hint { color: var(--muted); }
.warning, .check { background: rgba(224, 180, 34, .12); border-left: 3px solid #e0b422;
           padding: .5rem .9rem; border-radius: 4px; }
.error, .failed { background: rgba(224, 85, 85, .13); border-left: 3px solid #e05555;
         padding: .5rem .9rem; border-radius: 4px; }
details { margin: .4rem 0; }
summary { cursor: pointer; color: var(--accent); }
summary:hover { text-decoration: underline; }
pre { background: #0e1110; border: 1px solid var(--line); border-radius: 6px;
      padding: .7rem; overflow-x: auto; font-size: .85rem; }
.add { color: var(--accent); } .del { color: #ff7070; } .hunk { color: var(--muted); }
"""
    """Style sheet of the page."""

    @staticmethod
    def render(report: UpdateReport) -> str:
        """
        Args:
            report (UpdateReport): The report.

        Returns:
            str: The report as HTML page.
        """

        title: str = f"{report.mod_name}: reskin update to {report.target_version}"
        parts: list[str] = [
            "<!DOCTYPE html>",
            '<html lang="en"><head><meta charset="utf-8">',
            f"<title>{escape(title)}</title>",
            f"<style>{HtmlReportWriter.STYLE}</style></head><body>",
            f"<h1>{escape(title)}</h1>",
            f"<p>Update from version(s) {escape(', '.join(report.source_versions))}, "
            f"applied with Dynamic Interface Updater {escape(report.tool_version)}. "
            f"{report.conflict_count} conflict(s), {report.problem_count} "
            "problem(s).</p>",
            f'<p class="{ReportTexts.get_verdict(report)}"><strong>'
            f"{escape(ReportTexts.describe_verdict(report))}</strong></p>",
            "<ul>",
            *(f"<li>{escape(check)}</li>" for check in ReportTexts.list_checks(report)),
            "</ul>",
            "<table><tr><th>File</th><th>Result</th><th>Based on</th><th>Applied</th>"
            "<th>Conflicts</th><th>Problems</th></tr>",
        ]
        for file in report.files:
            parts.append(
                f"<tr><td><code>{escape(file.path)}</code></td>"
                f"<td>{escape(ReportTexts.STATUSES[file.status])}</td>"
                f"<td>{escape(file.base_version or '–')}</td>"
                f"<td>{file.written_count}</td><td>{len(file.conflicts)}</td>"
                f"<td>{ReportTexts.count_problems(file)}</td></tr>"
            )
        parts.append("</table>")

        for file in report.files:
            parts += HtmlReportWriter.__render_file(file)

        parts.append("</body></html>")

        return "\n".join(parts) + "\n"

    @staticmethod
    def __render_file(file: FileReport) -> list[str]:
        """
        Args:
            file (FileReport): A file's section.

        Returns:
            list[str]: HTML of the section.
        """

        parts: list[str] = [
            f"<h2><code>{escape(file.path)}</code></h2>",
            f"<p>{escape(ReportTexts.describe_result(file))}</p>",
        ]
        warning: Optional[str] = ReportTexts.describe_base_warning(file)
        if warning is not None:
            parts.append(f'<p class="warning">{escape(warning)}</p>')
        if file.error is not None:
            parts.append(f'<p class="error">{escape(file.error)}</p>')
        if file.reskin_changes or file.already_present:
            parts.append(
                f"<p>{file.reskin_changes} own change(s) of the reskin kept; "
                f"{file.already_present} change(s) of the update were already "
                "present.</p>"
            )

        parts += HtmlReportWriter.__section(
            "Conflicts",
            [HtmlReportWriter.__render_conflict(d) for d in file.conflicts],
            ReportTexts.CONFLICT_HINT,
        )
        parts += HtmlReportWriter.__section(
            "New parts to restyle",
            [
                f"<code>{escape(item.label)}</code> ({escape(item.type)})"
                for item in file.restyle
            ],
            ReportTexts.RESTYLE_HINT,
        )
        parts += HtmlReportWriter.__section(
            "Applied changes",
            [
                HtmlReportWriter.__render_change(change, last_frame)
                for change, last_frame in ChangeFormatter.group_frames(file.applied)
            ],
            collapsed=True,
        )
        if file.scripts:
            parts.append(f"<h3>Scripts ({len(file.scripts)})</h3>")
            for script in file.scripts:
                parts += HtmlReportWriter.__render_script(script)
        parts += HtmlReportWriter.__section(
            "Not written",
            [
                f"<code>{escape(failure.decision.label)}</code> "
                f"({escape(failure.decision.field)}): {escape(failure.reason)}"
                for failure in file.failures
            ],
        )
        parts += HtmlReportWriter.__section(
            "Restored for the new version",
            [f"<code>{escape(kept.decision.label)}</code>" for kept in file.kept],
            ReportTexts.KEPT_HINT,
            collapsed=True,
        )
        parts += HtmlReportWriter.__section(
            "Not verified",
            [
                f"<code>{escape(d.label)}</code> ({escape(d.field)})"
                for d in file.unverified
            ],
            "The check of the written file did not find these changes.",
        )
        parts += HtmlReportWriter.__section(
            "Parts of the old version missing in the reskin",
            [f"<code>{escape(label)}</code>" for label in file.unmatched_base],
            ReportTexts.UNMATCHED_HINT,
            collapsed=True,
        )

        return parts

    @staticmethod
    def __section(
        title: str, items: list[str], hint: Optional[str] = None, collapsed: bool = False
    ) -> list[str]:
        """
        Args:
            title (str): Title of the section.
            items (list[str]): HTML of the list items; the section is left out without
                any.
            hint (Optional[str], optional): Explanation (text). Defaults to None.
            collapsed (bool, optional): Whether the list starts collapsed. Defaults to
                False.

        Returns:
            list[str]: HTML of the section.
        """

        if not items:
            return []

        parts: list[str] = [f"<h3>{escape(title)} ({len(items)})</h3>"]
        if hint is not None:
            parts.append(f'<p class="hint">{escape(hint)}</p>')

        item_list: str = "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"
        if collapsed:
            return parts + [f"<details><summary>Show</summary>{item_list}</details>"]

        return parts + [item_list]

    @staticmethod
    def __render_conflict(decision: MergeDecision) -> str:
        """
        Args:
            decision (MergeDecision): A conflict.

        Returns:
            str: HTML of the conflict.
        """

        values: str = ChangeFormatter.format_conflict(
            decision.field,
            decision.base,
            decision.update,
            decision.reskin,
            HtmlReportWriter.__quote,
        )

        return (
            f"<code>{escape(decision.label)}</code>, {escape(decision.subject)}: "
            f"{values} → "
            f"<strong>{escape(ReportTexts.OUTCOMES[decision.outcome])}</strong> "
            f"(<code>{escape(decision.conflict_id or '')}</code>)"
        )

    @staticmethod
    def __render_change(change: ElementChange, last_frame: Optional[int]) -> str:
        """
        Args:
            change (ElementChange): An applied change.
            last_frame (Optional[int]): Last frame of a run of frames, if any.

        Returns:
            str: HTML of the change.
        """

        line: str = (
            f"{escape(change.kind.capitalize())}: "
            f"<code>{escape(ChangeFormatter.get_label(change, last_frame))}</code>"
        )
        if change.kind != ChangeKind.Changed:
            type_change = change.fields.get("type")
            return (
                line
                if type_change is None
                else f"{line} ({escape(type_change.after or '')})"
            )

        return (
            f"{line}; "
            f"{ChangeFormatter.format_fields(change.fields, HtmlReportWriter.__quote)}"
        )

    @staticmethod
    def __render_script(script: ScriptReport) -> list[str]:
        """
        Args:
            script (ScriptReport): A script.

        Returns:
            list[str]: HTML of the script with its diffs in collapsible blocks.
        """

        parts: list[str] = [
            f"<h4><code>{escape(script.label)}</code>: "
            f"{escape(ReportTexts.OUTCOMES[script.outcome])}</h4>"
        ]
        for title, diff in (
            ("Changes of the update", script.update_diff),
            ("Changes of the reskin", script.reskin_diff),
        ):
            if diff:
                parts.append(
                    f"<details><summary>{escape(title)}</summary>"
                    f"<pre>{HtmlReportWriter.__render_diff(diff)}</pre></details>"
                )

        return parts

    @staticmethod
    def __render_diff(diff: str) -> str:
        """
        Args:
            diff (str): A unified diff.

        Returns:
            str: The diff as HTML with colored lines.
        """

        lines: list[str] = []
        for line in diff.splitlines():
            css_class: str = ""
            if line.startswith("@@"):
                css_class = "hunk"
            elif line.startswith("+") and not line.startswith("+++"):
                css_class = "add"
            elif line.startswith("-") and not line.startswith("---"):
                css_class = "del"

            text: str = escape(line)
            lines.append(
                f'<span class="{css_class}">{text}</span>' if css_class else text
            )

        return "\n".join(lines)

    @staticmethod
    def __quote(value: str) -> str:
        """
        Args:
            value (str): A value.

        Returns:
            str: The value as escaped HTML code.
        """

        return f"<code>{escape(value)}</code>"
