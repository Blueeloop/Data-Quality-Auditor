"""Command-line interface for the data quality auditor."""

from __future__ import annotations

import argparse
from pathlib import Path

from .core import profile, schema_from_dataframe
from .io import read_csv_table
from .report import write_html


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dq_auditor",
        description="Profile a CSV for missingness, duplicates, outliers, type errors and schema drift.",
    )
    parser.add_argument("csv", help="CSV file to audit")
    parser.add_argument(
        "--out",
        default="reports/audit.html",
        help="destination HTML report (default: reports/audit.html)",
    )
    parser.add_argument(
        "--baseline",
        help="optional baseline CSV used to detect schema drift",
    )
    parser.add_argument(
        "--key",
        action="append",
        default=[],
        help="column that should uniquely identify a row; repeat for composite keys",
    )
    parser.add_argument(
        "--missing-threshold",
        type=float,
        default=0.2,
        help="missing share required before a missingness issue is recorded (default: 0.2)",
    )
    parser.add_argument(
        "--outlier-factor",
        type=float,
        default=1.5,
        help="IQR multiplier for outlier detection (default: 1.5)",
    )
    parser.add_argument(
        "--title",
        default="Data Quality Audit",
        help="report title",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    table = read_csv_table(args.csv)
    expected_schema = None
    if args.baseline:
        expected_schema = schema_from_dataframe(read_csv_table(args.baseline))

    report = profile(
        table,
        expected_schema=expected_schema,
        key_columns=args.key or None,
        missing_threshold=args.missing_threshold,
        outlier_factor=args.outlier_factor,
        source=str(Path(args.csv)),
    )

    destination = write_html(
        report,
        args.out,
        title=args.title,
        source=str(Path(args.csv)),
    )

    counts = report.issue_counts
    print(f"Audited {report.n_rows:,} rows x {report.n_columns:,} columns")
    print(
        f"Issues: {counts['high']} high, {counts['medium']} medium, "
        f"{counts['low']} low"
    )
    print(f"Report: {destination}")
    return 0
