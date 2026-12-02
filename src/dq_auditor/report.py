"""Standalone HTML report generation."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Iterable

from .core import AuditReport, Issue


SEVERITY_LABEL = {
    "high": "High",
    "medium": "Medium",
    "low": "Low",
}


def _format_number(value: float | None) -> str:
    if value is None:
        return "—"
    if abs(value) >= 1_000_000:
        return f"{value:,.0f}"
    if abs(value) >= 1_000:
        return f"{value:,.1f}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _format_issue_examples(issue: Issue) -> str:
    if not issue.examples:
        return ""
    return "<br>".join(escape(example) for example in issue.examples)


def _issue_rows(issues: Iterable[Issue]) -> str:
    rows: list[str] = []
    for issue in issues:
        column = escape(issue.column) if issue.column else "—"
        examples = _format_issue_examples(issue)
        examples_html = f'<div class="examples">{examples}</div>' if examples else ""
        rows.append(
            "<tr>"
            f'<td><span class="badge {escape(issue.severity)}">{SEVERITY_LABEL.get(issue.severity, issue.severity)}</span></td>'
            f'<td><code>{escape(issue.code)}</code></td>'
            f"<td>{column}</td>"
            f"<td>{escape(issue.message)}{examples_html}</td>"
            f'<td class="num">{issue.count:,}</td>'
            "</tr>"
        )
    if not rows:
        return '<tr><td colspan="5" class="empty">No issues found.</td></tr>'
    return "\n".join(rows)


def _column_rows(report: AuditReport) -> str:
    rows: list[str] = []
    for column in sorted(report.columns.values(), key=lambda item: item.name.lower()):
        rows.append(
            "<tr>"
            f"<td><code>{escape(column.name)}</code></td>"
            f"<td>{escape(column.kind)}</td>"
            f'<td class="num">{column.non_null:,}</td>'
            f'<td class="num">{column.missing:,}</td>'
            f'<td class="num">{column.missing_pct:.1%}</td>'
            f'<td class="num">{column.unique:,}</td>'
            f'<td class="num">{column.type_errors:,}</td>'
            f'<td class="num">{column.outliers:,}</td>'
            f'<td class="num">{_format_number(column.minimum)}</td>'
            f'<td class="num">{_format_number(column.median)}</td>'
            f'<td class="num">{_format_number(column.maximum)}</td>'
            "</tr>"
        )
    if not rows:
        return '<tr><td colspan="11" class="empty">No columns found.</td></tr>'
    return "\n".join(rows)


def _schema_drift_section(report: AuditReport) -> str:
    drift = report.schema_drift
    if drift is None or not drift.has_drift:
        return ""

    blocks: list[str] = ['<section><h2>Schema drift</h2>']

    if drift.missing_columns:
        items = "".join(f"<li><code>{escape(name)}</code></li>" for name in drift.missing_columns)
        blocks.append(
            f"<h3>Missing from current table</h3><ul class=\"chips\">{items}</ul>"
        )

    if drift.extra_columns:
        items = "".join(f"<li><code>{escape(name)}</code></li>" for name in drift.extra_columns)
        blocks.append(
            f"<h3>Unexpected in current table</h3><ul class=\"chips\">{items}</ul>"
        )

    if drift.type_changes:
        rows = "".join(
            "<tr>"
            f"<td><code>{escape(name)}</code></td>"
            f"<td>{escape(expected)}</td>"
            f"<td>{escape(actual)}</td>"
            "</tr>"
            for name, expected, actual in drift.type_changes
        )
        blocks.append(
            "<h3>Type changes</h3>"
            "<table><thead><tr><th>Column</th><th>Baseline</th><th>Current</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )

    blocks.append("</section>")
    return "\n".join(blocks)


def render_html(
    report: AuditReport,
    *,
    title: str = "Data Quality Audit",
    source: str | None = None,
) -> str:
    """Render a standalone HTML report."""

    source_label = source or report.source
    counts = report.issue_counts
    summary = (
        f"{counts['high']} high, {counts['medium']} medium, {counts['low']} low"
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>
:root {{
  color-scheme: light;
  --bg: #f4f5f7;
  --panel: #ffffff;
  --ink: #1c2430;
  --muted: #667085;
  --line: #e4e7ec;
  --accent: #0f4c81;
  --high: #b42318;
  --high-bg: #fef3f2;
  --medium: #b54708;
  --medium-bg: #fffaeb;
  --low: #175cd3;
  --low-bg: #eff8ff;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 15px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
}}
main {{ max-width: 1180px; margin: 0 auto; padding: 36px 20px 64px; }}
header {{ margin-bottom: 28px; }}
h1 {{ margin: 0 0 6px; font-size: 34px; line-height: 1.15; letter-spacing: -0.02em; }}
h2 {{ margin: 32px 0 12px; font-size: 20px; letter-spacing: -0.01em; }}
h3 {{ margin: 20px 0 8px; font-size: 15px; }}
p {{ margin: 6px 0; }}
.subtitle {{ color: var(--muted); }}
.panel {{
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
}}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 22px 0; }}
.card {{ background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }}
.card .label {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; }}
.card .value {{ font-size: 25px; font-weight: 650; margin-top: 4px; font-variant-numeric: tabular-nums; }}
.card .note {{ color: var(--muted); font-size: 12px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
th, td {{ text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }}
th {{ color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; background: #fafbfc; }}
tbody tr:last-child td {{ border-bottom: 0; }}
td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
code {{ background: #f2f4f7; border: 1px solid #eaecf0; border-radius: 5px; padding: 1px 5px; font-size: 12px; }}
.badge {{ display: inline-block; border-radius: 999px; padding: 2px 8px; font-size: 11px; font-weight: 650; }}
.badge.high {{ color: var(--high); background: var(--high-bg); }}
.badge.medium {{ color: var(--medium); background: var(--medium-bg); }}
.badge.low {{ color: var(--low); background: var(--low-bg); }}
.examples {{ color: var(--muted); font-size: 12px; margin-top: 4px; word-break: break-word; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 7px; padding: 0; margin: 0; list-style: none; }}
.chips li {{ list-style: none; }}
.empty {{ color: var(--muted); text-align: center; padding: 18px; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 18px; }}
.assumptions {{ color: var(--muted); font-size: 13px; }}
.assumptions li {{ margin: 5px 0; }}
footer {{ margin-top: 32px; color: var(--muted); font-size: 12px; }}
@media (max-width: 720px) {{
  h1 {{ font-size: 27px; }}
  .panel {{ padding: 14px; }}
  table {{ font-size: 12px; }}
  th, td {{ padding: 7px 6px; }}
}}
</style>
</head>
<body>
<main>
  <header>
    <h1>{escape(title)}</h1>
    <p class="subtitle">Source: {escape(source_label)} &middot; Generated {escape(report.generated_at)}</p>
  </header>

  <section class="cards" aria-label="Summary">
    <div class="card"><div class="label">Rows</div><div class="value">{report.n_rows:,}</div></div>
    <div class="card"><div class="label">Columns</div><div class="value">{report.n_columns:,}</div></div>
    <div class="card"><div class="label">Issues</div><div class="value">{len(report.issues):,}</div><div class="note">{summary}</div></div>
    <div class="card"><div class="label">Missing cells</div><div class="value">{report.missing_cells:,}</div></div>
    <div class="card"><div class="label">Type errors</div><div class="value">{report.type_error_cells:,}</div></div>
    <div class="card"><div class="label">Outliers</div><div class="value">{report.outlier_cells:,}</div></div>
    <div class="card"><div class="label">Duplicate rows</div><div class="value">{report.duplicate_rows:,}</div></div>
  </section>

  <section class="panel">
    <h2>Findings</h2>
    <table>
      <thead><tr><th>Severity</th><th>Check</th><th>Column</th><th>Finding</th><th class="num">Count</th></tr></thead>
      <tbody>
        {_issue_rows(report.issues)}
      </tbody>
    </table>
  </section>

  <section class="panel">
    <h2>Column profile</h2>
    <table>
      <thead>
        <tr>
          <th>Column</th><th>Kind</th><th class="num">Non-null</th><th class="num">Missing</th>
          <th class="num">Missing %</th><th class="num">Unique</th><th class="num">Type errors</th>
          <th class="num">Outliers</th><th class="num">Min</th><th class="num">Median</th><th class="num">Max</th>
        </tr>
      </thead>
      <tbody>
        {_column_rows(report)}
      </tbody>
    </table>
  </section>

  {_schema_drift_section(report)}

  <section class="panel assumptions">
    <h2>How to read this report</h2>
    <ul>
      <li>Missing values include blanks and common placeholders such as <code>-</code>, <code>N/A</code>, <code>null</code> and <code>..</code>.</li>
      <li>Numeric parsing removes thousands separators, currency symbols and percent signs. Parentheses are read as negative values. Percentages are kept in percentage points, not converted to fractions.</li>
      <li>Column kinds are inferred from the data unless an expected schema is supplied. A column is treated as numeric or datetime when at least 80% of non-missing values parse successfully.</li>
      <li>Outliers use the 1.5 x IQR rule on parsed numeric values. This is a screening rule, not proof that a value is wrong.</li>
      <li>Schema drift is reported only when a baseline schema is supplied. A type change is diagnosed from the current table's inferred kind.</li>
      <li>Duplicate rows are exact matches across every column. Duplicate keys are reported only when key columns are supplied.</li>
    </ul>
  </section>

  <footer>Generated by <code>dq_auditor</code>. The original data is never modified.</footer>
</main>
</body>
</html>
"""


def write_html(
    report: AuditReport,
    path: str | Path,
    *,
    title: str = "Data Quality Audit",
    source: str | None = None,
) -> Path:
    """Write the HTML report and return the destination path."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        render_html(report, title=title, source=source),
        encoding="utf-8",
    )
    return destination
