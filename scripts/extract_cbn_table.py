"""Extract CBN Table A.10 into two small audit-friendly CSV files.

The source workbook is CBN's 2025 financial statistics release. Table A.10
changes its sector breakdown in 2014, so the old and new schemas are written
as separate files. This keeps the real schema break visible instead of
flattening it away.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from openpyxl import load_workbook


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = (
    PROJECT_ROOT.parents[1]
    / "Day-03"
    / "Nigerian-Banking-Sector-Health-Check"
    / "data"
    / "raw"
    / "cbn_2025_financial_statistics.xlsx"
)

PRE_COLUMNS = [
    "period",
    "agriculture_forestry_fishery",
    "manufacturing",
    "mining_and_quarrying",
    "real_estate_and_construction",
    "bills_discounted",
    "domestic_trade",
    "exports",
    "imports",
    "public_utilities",
    "transport_and_communications",
    "credit_to_financial_institutions",
    "government",
    "personal_and_professional",
    "miscellaneous",
    "total",
]

POST_COLUMNS = [
    "period",
    "agriculture",
    "mining_and_quarrying",
    "manufacturing",
    "industry_oil_and_gas",
    "industry_power_and_energy",
    "construction",
    "trade_general_commerce",
    "government",
    "services_real_estate",
    "services_finance_insurance_capital_market",
    "services_education",
    "services_oil_and_gas",
    "services_power_and_energy",
    "services_others",
    "total",
]


def _cell(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _write_csv(path: Path, columns: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_cell(value) for value in row])


def extract(source: Path, out_dir: Path) -> tuple[Path, Path]:
    workbook = load_workbook(source, read_only=True, data_only=True)
    sheet = workbook["A10"]

    pre_rows = [
        list(row)
        for row in sheet.iter_rows(min_row=7, max_row=39, max_col=16, values_only=True)
    ]

    post_rows: list[list[object]] = []
    for row in sheet.iter_rows(min_row=42, max_col=16, values_only=True):
        period = row[0]
        if period is None or str(period).strip() == "":
            break
        post_rows.append(list(row))

    pre_path = out_dir / "cbn_sectoral_credit_pre2014.csv"
    post_path = out_dir / "cbn_sectoral_credit_2014plus.csv"
    _write_csv(pre_path, PRE_COLUMNS, pre_rows)
    _write_csv(post_path, POST_COLUMNS, post_rows)
    return pre_path, post_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE,
        help="path to the CBN financial statistics workbook",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=PROJECT_ROOT / "data",
        help="directory for the extracted CSVs",
    )
    args = parser.parse_args()

    pre_path, post_path = extract(args.source, args.out_dir)
    print(f"Wrote {pre_path}")
    print(f"Wrote {post_path}")


if __name__ == "__main__":
    main()
