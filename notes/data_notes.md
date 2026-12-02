# Data notes

## Source

The example audit uses Table A.10, *Sectoral Distribution of Commercial Banks' Loans and Advances*, from the Central Bank of Nigeria's 2025 financial statistics workbook. The source workbook is the raw file used in the banking-sector project in this portfolio.

- Table unit: ₦ billion.
- Coverage: 1981-2025.
- The table changes its sector breakdown in 2014.
- The source includes a footnote marker in the title and a note about the March 2014 IFRS change. Neither is treated as data.

## Extraction

`scripts/extract_cbn_table.py` reads the `A10` sheet directly with `openpyxl` and writes two CSVs:

| Output | Source rows | Period coverage | Rows | Columns |
|---|---|---:|---:|---:|
| `cbn_sectoral_credit_pre2014.csv` | 7-39 | 1981-2013 | 33 | 16 |
| `cbn_sectoral_credit_2014plus.csv` | 42 onward | 2014-2025 | 28 | 16 |

The old table uses a multi-row header. The extractor combines the header text into readable column names. The 2014+ table has a separate two-row header, and its data rows include both annual values and quarterly `Q1`-`Q4` values.

The original cell values are written as strings. This matters because the source uses `-` as a placeholder. If the extractor wrote a numeric column, `-` would become `NaN` and the missingness pattern would be harder to inspect. Keeping the token makes the audit explicit.

## Column definitions

### 1981-2013

| Column | Source label |
|---|---|
| `agriculture_forestry_fishery` | Agriculture, Forestry and Fishery |
| `manufacturing` | Manufacturing |
| `mining_and_quarrying` | Mining and Quarrying |
| `real_estate_and_construction` | Real Estate and Construction |
| `bills_discounted` | Bills Discounted |
| `domestic_trade` | Domestic Trade |
| `exports` | Exports |
| `imports` | Imports |
| `public_utilities` | Public Utilities |
| `transport_and_communications` | Transport and Communications |
| `credit_to_financial_institutions` | Credit to Financial Institutions |
| `government` | Government |
| `personal_and_professional` | Personal and Professional |
| `miscellaneous` | Miscellaneous |
| `total` | Total |

### 2014-2025

| Column | Source label |
|---|---|
| `agriculture` | Agriculture |
| `mining_and_quarrying` | Mining & Quarrying |
| `manufacturing` | Manufacturing |
| `industry_oil_and_gas` | Industry: Oil & Gas |
| `industry_power_and_energy` | Industry: Power & Energy |
| `construction` | Construction |
| `trade_general_commerce` | Trade/General Commerce |
| `government` | Government |
| `services_real_estate` | Services: Real Estate |
| `services_finance_insurance_capital_market` | Services: Finance, Insurance & Capital Market |
| `services_education` | Services: Education |
| `services_oil_and_gas` | Services: Oil & Gas |
| `services_power_and_energy` | Services: Power and Energy |
| `services_others` | Services: Others |
| `total` | Total |

## What the audit found

### Missingness

Nine old-table columns have at least 20% missing values when `-` is treated as missing:

| Column | Missing | Share |
|---|---:|---:|
| `bills_discounted` | 29 / 33 | 87.9% |
| `personal_and_professional` | 24 / 33 | 72.7% |
| `domestic_trade` | 19 / 33 | 57.6% |
| `credit_to_financial_institutions` | 14 / 33 | 42.4% |
| `public_utilities` | 14 / 33 | 42.4% |
| `real_estate_and_construction` | 14 / 33 | 42.4% |
| `transport_and_communications` | 14 / 33 | 42.4% |
| `government` | 13 / 33 | 39.4% |
| `imports` | 13 / 33 | 39.4% |

The pattern is concentrated in the earlier years and in categories that were not consistently reported. It should be read as a reporting-coverage issue, not as evidence that credit was zero.

### Duplicates and keys

There are no exact duplicate rows in either extracted table.

The 2014+ table has 28 rows but only 12 distinct years. Because quarterly rows reuse `Q1`-`Q4` labels, `period` alone is not a unique key. The auditor reports 16 rows in duplicate key groups. A real analysis would need a combined `year` and `frequency` key, or a date field.

### Type errors and schema drift

When the 1981-2013 table is used as the baseline, the 2014+ table shows:

- 11 baseline columns missing;
- 11 new columns present;
- one type change: `period` is numeric in the old table and text in the new table.

The 16 `Q1`-`Q4` labels are also reported as type errors when the numeric `period` expectation is applied. This is a useful demonstration of why a schema check and a type check should be read together: the type error is a symptom of the format change.

### Outliers

The IQR rule flags several historical columns, especially series that grow strongly over time. These are screening flags. A time-series outlier test with a trend or a log transform would be more appropriate than a pooled IQR rule for long economic series.

## Assumptions

- `-` means not reported or not applicable. It is not read as zero.
- Values are kept in the source unit, ₦ billion. No deflation, exchange-rate conversion or per-capita adjustment is applied.
- The old and new sector definitions are not assumed to be directly comparable. The audit reports the rename and split rather than forcing a mapping.
- Annual and quarterly rows are not converted to a common frequency. The mixed frequency is treated as a data quality finding.
- The IQR rule is applied to the pooled column. For a long time series, this can flag genuine growth rather than errors.
- The auditor is descriptive. It does not establish causality or verify the underlying CBN returns.

## Limitations

- The audit cannot know whether a missing value should be zero, an unavailable estimate or a suppressed figure.
- An inferred numeric column can still contain a meaningful code (for example, a year). Expected schemas should be supplied when the domain meaning matters.
- Schema drift compares names and inferred kinds, not definitions. A renamed column with the same label can still represent a different concept.
- Exact duplicate detection will miss near-duplicates with whitespace, case or rounding differences.
- The HTML report is intentionally dependency-light. It is not a BI dashboard and does not persist history between runs.

## Reproduce

```bash
py -3 scripts/extract_cbn_table.py --source "path/to/cbn_2025_financial_statistics.xlsx"
py -3 scripts/build_reports.py
py -3 -m unittest discover -s tests -v
```
