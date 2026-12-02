# Data Quality Auditor

A small, reusable Python package for screening tabular data before analysis. It flags missingness, duplicate rows and keys, IQR outliers, type errors, and schema drift, then writes a standalone HTML report.

The example audit uses CBN Table A.10, *Sectoral Distribution of Commercial Banks' Loans and Advances*. The table changes its sector breakdown in 2014, which makes it a useful real-world test of schema drift and mixed-frequency period labels.

## Research question

Can I build a reusable tool that catches common data quality failures before they silently shape an analysis?

## What it checks

| Check | What it does |
|---|---|
| Missingness | Counts blanks and common placeholders such as `-`, `N/A`, `null` and `..`; reports missing share per column. |
| Duplicates | Finds exact duplicate rows and optional duplicate key combinations. |
| Outliers | Flags values outside the 1.5 x IQR fence for parsed numeric columns. |
| Type errors | Parses numeric, datetime and boolean-looking columns; reports non-missing values that fail. |
| Schema drift | Compares the current columns and inferred kinds with a baseline table. |
| HTML report | Produces a self-contained report with summary cards, findings and a column profile. |

## Headline findings from the CBN example

The old table (1981-2013) has **33 annual rows** and **16 columns**. The current table (2014-2025) has **28 rows**, mixing annual and quarterly observations.

- The 1981-2013 table has **9 columns with at least 20% missing values**, led by `bills_discounted` at **87.9%**, `personal_and_professional` at **72.7%** and `domestic_trade` at **57.6%**.
- The 2014-2025 table has **11 expected columns missing**, **11 unexpected columns present**, and **1 type change**: `period` moves from numeric years to text labels that include `Q1`-`Q4`.
- The current `period` column is not a unique key: **16 rows** share a period label because quarters repeat across years.
- The auditor also flags **16 type errors** in `period` when the old numeric baseline is applied, and **9 columns with IQR outliers** in the old table. Those outliers are screening flags, not proof that the values are wrong.
- No exact duplicate rows were found in either table.

The practical result is that the 2014 format break is visible before any trend analysis. The report does not claim that the later series is incorrect; it shows where a reader would need to reconcile definitions and frequency first.

## Reports

- [1981-2013 audit](reports/cbn_sectoral_credit_pre2014.html)
- [2014-2025 audit with schema drift against 1981-2013](reports/cbn_sectoral_credit_2014plus.html)

## Quick start

```bash
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

Build the example reports and run the tests:

```bash
py -3 scripts/build_reports.py
py -3 -m unittest discover -s tests -v
```

If you do not want to install the package, set `PYTHONPATH=src` before running the scripts on Windows:

```bat
set PYTHONPATH=src
py -3 scripts/build_reports.py
```

## API

```python
from pathlib import Path

import pandas as pd

from dq_auditor import profile, schema_from_dataframe, write_html

current = pd.read_csv("data/current.csv", dtype=str, keep_default_na=False)
baseline = pd.read_csv("data/baseline.csv", dtype=str, keep_default_na=False)

report = profile(
    current,
    expected_schema=schema_from_dataframe(baseline),
    key_columns=["period"],
    source="current.csv",
)

write_html(
    report,
    "reports/audit.html",
    title="Data quality audit",
    source="current.csv",
)
```

`profile()` returns an `AuditReport` with:

- `issues`: a list of `Issue` objects sorted by severity;
- `columns`: a dictionary of `ColumnProfile` objects;
- `duplicate_rows`, `duplicate_columns`, `missing_cells`, `type_error_cells` and `outlier_cells`;
- `schema_drift`: a `SchemaDrift` object when a baseline is supplied;
- `to_dict()` for JSON-friendly downstream use.

## Command line

```bash
dq-auditor data/cbn_sectoral_credit_2014plus.csv \
  --baseline data/cbn_sectoral_credit_pre2014.csv \
  --key period \
  --out reports/cbn_sectoral_credit_2014plus.html \
  --title "CBN Sectoral Credit Audit: 2014-2025"
```

Useful options:

- `--missing-threshold 0.2`: minimum missing share before a missingness issue is recorded.
- `--outlier-factor 1.5`: IQR multiplier for outlier detection.
- `--key period`: repeat for composite keys.
- `--baseline path/to/old.csv`: compare the current schema with an earlier file.

The CLI reads CSVs as strings so that original tokens are preserved. It never edits the input file.

## How parsing works

The auditor is deliberately conservative and documents its assumptions in the HTML report:

- Missing tokens include blanks, `-`, `--`, `.`, `..`, `N/A`, `NA`, `NaN`, `None`, `null`, `not available`, `not applicable` and `#N/A`.
- Numeric parsing removes thousands separators, spaces and currency symbols (`₦`, `$`, `£`, `€`, `¥`). Parentheses are read as negative values. Percent signs are removed but percentages stay in percentage points; `12.5%` becomes `12.5`, not `0.125`.
- A column is inferred as numeric or datetime when at least 80% of non-missing values parse successfully. An expected schema overrides inference and is used to report type errors.
- Outliers use the 1.5 x IQR rule. A value can be a real structural break, a reporting change or a genuine error; the flag is a prompt to inspect, not a verdict.
- Schema drift compares column names and inferred kinds. Renames appear as one missing and one extra column.
- Duplicate rows are exact matches across every column. Duplicate keys are reported only when key columns are supplied.

## CBN data notes

- Source: CBN 2025 financial statistics workbook, Table A.10, *Sectoral Distribution of Commercial Banks' Loans and Advances*.
- Unit: ₦ billion, as labelled in the source table.
- The extraction script writes two CSVs because the table's sector breakdown changes in 2014:
  - `data/cbn_sectoral_credit_pre2014.csv`;
  - `data/cbn_sectoral_credit_2014plus.csv`.
- The pre-2014 table uses annual observations. The 2014+ table includes annual values and quarterly `Q1`-`Q4` rows, so `period` is intentionally not treated as a unique key.
- Hyphens in the source are treated as missing values, not zeros.
- The source title contains a footnote marker (`1`). It is excluded from the extracted column names.

Regenerate the CSVs from the workbook with:

```bash
py -3 scripts/extract_cbn_table.py --source "path/to/cbn_2025_financial_statistics.xlsx"
```

The default path points to the copy used to build this project. Pass `--source` when running elsewhere.

## Project structure

```text
src/dq_auditor/
  core.py       profiling checks and report data structures
  io.py         CSV input helper
  report.py     standalone HTML rendering
  cli.py        command-line interface
scripts/
  extract_cbn_table.py   extract the CBN example tables
  build_reports.py       build both example reports
tests/
  test_core.py           unit and CLI tests
data/                    extracted CBN tables
reports/                 generated HTML reports
notes/data_notes.md      detailed source and interpretation notes
```

## Sources

- Central Bank of Nigeria, *2025 Financial Statistics* (Table A.10).
- The CBN workbook used for the example is the same raw file used in the banking-sector project in this portfolio.

The example is a data quality screen, not a causal analysis of credit allocation. See [data notes](notes/data_notes.md) for the full caveats.
