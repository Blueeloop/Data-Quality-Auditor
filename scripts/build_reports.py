"""Build the CBN example audit reports."""

from __future__ import annotations

from pathlib import Path

from dq_auditor import profile, read_csv_table, schema_from_dataframe, write_html


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
REPORT_DIR = PROJECT_ROOT / "reports"


def main() -> None:
    pre_path = DATA_DIR / "cbn_sectoral_credit_pre2014.csv"
    post_path = DATA_DIR / "cbn_sectoral_credit_2014plus.csv"

    pre_table = read_csv_table(pre_path)
    post_table = read_csv_table(post_path)

    pre_report = profile(
        pre_table,
        key_columns=["period"],
        source=str(pre_path.relative_to(PROJECT_ROOT)),
    )
    post_report = profile(
        post_table,
        expected_schema=schema_from_dataframe(pre_table),
        key_columns=["period"],
        source=str(post_path.relative_to(PROJECT_ROOT)),
    )

    pre_destination = write_html(
        pre_report,
        REPORT_DIR / "cbn_sectoral_credit_pre2014.html",
        title="CBN Sectoral Credit Audit: 1981-2013",
        source=str(pre_path.relative_to(PROJECT_ROOT)),
    )
    post_destination = write_html(
        post_report,
        REPORT_DIR / "cbn_sectoral_credit_2014plus.html",
        title="CBN Sectoral Credit Audit: 2014-2025",
        source=str(post_path.relative_to(PROJECT_ROOT)),
    )

    for label, report, destination in (
        ("1981-2013", pre_report, pre_destination),
        ("2014-2025", post_report, post_destination),
    ):
        counts = report.issue_counts
        print(
            f"{label}: {report.n_rows} rows x {report.n_columns} columns, "
            f"{counts['high']} high / {counts['medium']} medium / {counts['low']} low"
        )
        print(f"  {destination.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
