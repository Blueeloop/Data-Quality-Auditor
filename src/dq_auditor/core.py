"""Core profiling checks for the data quality auditor."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Any, Mapping, Sequence

import pandas as pd


MISSING_TOKENS = {
    "",
    "-",
    "--",
    ".",
    "..",
    "n/a",
    "na",
    "nan",
    "none",
    "null",
    "not available",
    "not applicable",
    "#n/a",
}

TYPE_ALIASES = {
    "bool": "boolean",
    "boolean": "boolean",
    "category": "categorical",
    "categorical": "categorical",
    "date": "datetime",
    "datetime": "datetime",
    "float": "numeric",
    "int": "numeric",
    "integer": "numeric",
    "number": "numeric",
    "numeric": "numeric",
    "str": "text",
    "string": "text",
    "text": "text",
}

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass(frozen=True)
class Issue:
    """A single audit finding."""

    code: str
    severity: str
    message: str
    column: str | None = None
    count: int = 0
    examples: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "column": self.column,
            "count": self.count,
            "examples": list(self.examples),
        }


@dataclass(frozen=True)
class ColumnProfile:
    """Profile for one column."""

    name: str
    dtype: str
    kind: str
    non_null: int
    missing: int
    missing_pct: float
    unique: int
    type_errors: int
    outliers: int
    minimum: float | None = None
    median: float | None = None
    maximum: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "dtype": self.dtype,
            "kind": self.kind,
            "non_null": self.non_null,
            "missing": self.missing,
            "missing_pct": self.missing_pct,
            "unique": self.unique,
            "type_errors": self.type_errors,
            "outliers": self.outliers,
            "minimum": self.minimum,
            "median": self.median,
            "maximum": self.maximum,
        }


@dataclass(frozen=True)
class SchemaDrift:
    """Difference between a baseline schema and the current table."""

    missing_columns: tuple[str, ...] = ()
    extra_columns: tuple[str, ...] = ()
    type_changes: tuple[tuple[str, str, str], ...] = ()

    @property
    def has_drift(self) -> bool:
        return bool(self.missing_columns or self.extra_columns or self.type_changes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "missing_columns": list(self.missing_columns),
            "extra_columns": list(self.extra_columns),
            "type_changes": [list(item) for item in self.type_changes],
        }


@dataclass
class AuditReport:
    """Result returned by :func:`profile`."""

    n_rows: int
    n_columns: int
    columns: dict[str, ColumnProfile]
    issues: list[Issue] = field(default_factory=list)
    duplicate_rows: int = 0
    duplicate_columns: int = 0
    schema_drift: SchemaDrift | None = None
    generated_at: str = ""
    source: str = "dataframe"

    @property
    def missing_cells(self) -> int:
        return sum(column.missing for column in self.columns.values())

    @property
    def type_error_cells(self) -> int:
        return sum(column.type_errors for column in self.columns.values())

    @property
    def outlier_cells(self) -> int:
        return sum(column.outliers for column in self.columns.values())

    @property
    def issue_counts(self) -> dict[str, int]:
        counts = Counter(issue.severity for issue in self.issues)
        return {key: counts.get(key, 0) for key in ("high", "medium", "low")}

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_rows": self.n_rows,
            "n_columns": self.n_columns,
            "columns": {name: column.to_dict() for name, column in self.columns.items()},
            "issues": [issue.to_dict() for issue in self.issues],
            "duplicate_rows": self.duplicate_rows,
            "duplicate_columns": self.duplicate_columns,
            "schema_drift": self.schema_drift.to_dict() if self.schema_drift else None,
            "generated_at": self.generated_at,
            "source": self.source,
        }


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        if bool(pd.isna(value)):
            return True
    except (TypeError, ValueError):
        pass
    if isinstance(value, str):
        return value.strip().lower() in MISSING_TOKENS
    return False


def _missing_mask(series: pd.Series) -> pd.Series:
    return series.map(_is_missing).astype(bool)


def _clean_numeric(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text == "":
        return None
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    text = text.replace(",", "").replace(" ", "")
    for symbol in ("₦", "$", "£", "€", "¥"):
        text = text.replace(symbol, "")
    text = text.replace("−", "-").replace("–", "-")
    if text.endswith("%"):
        text = text[:-1]
    if text.startswith("+"):
        text = text[1:]
    if negative:
        text = "-" + text
    return text


def _parse_numeric(series: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
    missing = _missing_mask(series)
    cleaned = series.map(_clean_numeric)
    parsed = pd.to_numeric(cleaned, errors="coerce")
    parsed = parsed.mask(missing)
    bad = (~missing) & parsed.isna()
    return parsed, missing, bad


def _parse_datetime(series: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
    missing = _missing_mask(series)
    cleaned = series.map(lambda value: value.strip() if isinstance(value, str) else value)
    parsed = pd.to_datetime(cleaned, errors="coerce", format="mixed")
    parsed = parsed.mask(missing)
    bad = (~missing) & parsed.isna()
    return parsed, missing, bad


def _normalize_kind(value: str | None) -> str | None:
    if value is None:
        return None
    return TYPE_ALIASES.get(str(value).strip().lower(), str(value).strip().lower())


def _infer_kind(series: pd.Series, threshold: float = 0.8) -> str:
    missing = _missing_mask(series)
    non_null = int((~missing).sum())
    if non_null == 0:
        return "empty"

    _, _, numeric_bad = _parse_numeric(series)
    if (non_null - int(numeric_bad.sum())) / non_null >= threshold:
        return "numeric"

    _, _, datetime_bad = _parse_datetime(series)
    if (non_null - int(datetime_bad.sum())) / non_null >= threshold:
        return "datetime"

    values = {
        str(value).strip().lower()
        for value in series[~missing].tolist()
    }
    if values <= {"true", "false", "yes", "no", "y", "n", "0", "1"} and len(values) <= 2:
        return "boolean"

    return "text"


def _type_error_mask(series: pd.Series, kind: str) -> tuple[pd.Series, pd.Series]:
    if kind == "numeric":
        parsed, missing, bad = _parse_numeric(series)
        return bad, parsed
    if kind == "datetime":
        parsed, missing, bad = _parse_datetime(series)
        return bad, parsed
    if kind == "boolean":
        missing = _missing_mask(series)
        allowed = {"true", "false", "yes", "no", "y", "n", "0", "1"}
        values = series.map(lambda value: str(value).strip().lower() if not _is_missing(value) else None)
        bad = (~missing) & ~values.isin(allowed)
        return bad, pd.Series([pd.NA] * len(series), index=series.index, dtype="object")
    return pd.Series(False, index=series.index), pd.Series([pd.NA] * len(series), index=series.index, dtype="object")


def _outlier_mask(numeric: pd.Series, factor: float) -> pd.Series:
    valid = numeric.dropna()
    if len(valid) < 4:
        return pd.Series(False, index=numeric.index)
    q1, q3 = valid.quantile([0.25, 0.75]).tolist()
    iqr = q3 - q1
    if iqr <= 0:
        return pd.Series(False, index=numeric.index)
    lower = q1 - factor * iqr
    upper = q3 + factor * iqr
    return ((numeric < lower) | (numeric > upper)).fillna(False)


def _value_examples(series: pd.Series, mask: pd.Series, limit: int) -> tuple[str, ...]:
    values = series[mask].head(limit).tolist()
    return tuple(str(value) for value in values)


def _row_examples(
    df: pd.DataFrame,
    mask: pd.Series,
    limit: int,
    columns: Sequence[object] | None = None,
) -> tuple[str, ...]:
    examples: list[str] = []
    subset = df.loc[mask, list(columns)] if columns else df[mask]
    for _, row in subset.head(limit).iterrows():
        cells = ", ".join(f"{column}={value}" for column, value in row.items())
        examples.append(cells[:300])
    return tuple(examples)


def schema_from_dataframe(df: pd.DataFrame) -> dict[str, str]:
    """Build an expected-schema mapping from a baseline table."""

    schema: dict[str, str] = {}
    for position, raw_name in enumerate(df.columns):
        name = str(raw_name)
        if name in schema:
            continue
        schema[name] = _infer_kind(df.iloc[:, position])
    return schema


def compare_schema(
    df: pd.DataFrame,
    expected_schema: Mapping[str, str] | Sequence[str],
) -> SchemaDrift:
    """Compare the current table with a baseline schema."""

    if isinstance(expected_schema, Mapping):
        expected = {str(name): _normalize_kind(kind) for name, kind in expected_schema.items()}
    else:
        expected = {str(name): None for name in expected_schema}

    actual_columns = [str(name) for name in df.columns]
    actual_set = set(actual_columns)

    missing_columns = tuple(name for name in expected if name not in actual_set)
    extra_columns = tuple(name for name in actual_columns if name not in expected)

    type_changes: list[tuple[str, str, str]] = []
    for name, expected_kind in expected.items():
        if expected_kind is None:
            continue
        positions = [index for index, column in enumerate(df.columns) if str(column) == name]
        if not positions:
            continue
        actual_kind = _infer_kind(df.iloc[:, positions[0]])
        if actual_kind != expected_kind:
            type_changes.append((name, expected_kind, actual_kind))

    return SchemaDrift(
        missing_columns=missing_columns,
        extra_columns=extra_columns,
        type_changes=tuple(type_changes),
    )


def profile(
    df: pd.DataFrame,
    *,
    expected_schema: Mapping[str, str] | Sequence[str] | None = None,
    key_columns: Sequence[str] | None = None,
    missing_threshold: float = 0.2,
    outlier_factor: float = 1.5,
    max_examples: int = 3,
    source: str = "dataframe",
) -> AuditReport:
    """Profile a table and return an :class:`AuditReport`.

    Parameters
    ----------
    df:
        Table to audit. String-valued tables are supported; numeric and date
        parsing is attempted without mutating the input.
    expected_schema:
        Optional baseline mapping of column name to expected kind, or a
        sequence of expected column names. Drift is reported when present.
    key_columns:
        Optional columns that should uniquely identify a row.
    missing_threshold:
        Minimum missing share before a column-level missingness issue is
        recorded. The column profile always reports exact missingness.
    outlier_factor:
        IQR multiplier for outlier detection.
    max_examples:
        Maximum number of example values or rows attached to an issue.
    source:
        Label written into the report.
    """

    if not isinstance(df, pd.DataFrame):
        raise TypeError("profile() expects a pandas DataFrame")

    if missing_threshold < 0 or missing_threshold > 1:
        raise ValueError("missing_threshold must be between 0 and 1")
    if outlier_factor <= 0:
        raise ValueError("outlier_factor must be positive")

    expected_kinds: dict[str, str | None] = {}
    if expected_schema is not None:
        if isinstance(expected_schema, Mapping):
            expected_kinds = {
                str(name): _normalize_kind(kind) for name, kind in expected_schema.items()
            }
        else:
            expected_kinds = {str(name): None for name in expected_schema}

    column_profiles: dict[str, ColumnProfile] = {}
    issues: list[Issue] = []
    duplicate_columns = int(df.columns.duplicated().sum())

    for position, raw_name in enumerate(df.columns):
        raw_name = str(raw_name)
        name = raw_name
        if name in column_profiles:
            suffix = 2
            while f"{raw_name} #{suffix}" in column_profiles:
                suffix += 1
            name = f"{raw_name} #{suffix}"

        series = df.iloc[:, position]
        missing = _missing_mask(series)
        non_null = int((~missing).sum())
        missing_count = int(missing.sum())
        missing_pct = missing_count / len(series) if len(series) else 0.0

        kind = expected_kinds.get(raw_name)
        if kind is None:
            kind = _infer_kind(series)

        bad_mask, parsed = _type_error_mask(series, kind)
        type_errors = int(bad_mask.sum())

        outlier_mask = pd.Series(False, index=series.index)
        minimum = median = maximum = None
        if kind == "numeric":
            numeric = parsed.astype("float64")
            outlier_mask = _outlier_mask(numeric, outlier_factor)
            valid = numeric.dropna()
            if not valid.empty:
                minimum = float(valid.min())
                median = float(valid.median())
                maximum = float(valid.max())

        column_profiles[name] = ColumnProfile(
            name=name,
            dtype=str(series.dtype),
            kind=kind,
            non_null=non_null,
            missing=missing_count,
            missing_pct=missing_pct,
            unique=int(series[~missing].nunique(dropna=True)),
            type_errors=type_errors,
            outliers=int(outlier_mask.sum()),
            minimum=minimum,
            median=median,
            maximum=maximum,
        )

        if missing_count and missing_pct >= missing_threshold:
            severity = "high" if missing_pct >= 0.5 else "medium" if missing_pct >= 0.1 else "low"
            issues.append(
                Issue(
                    code="missing_values",
                    severity=severity,
                    column=name,
                    count=missing_count,
                    message=(
                        f"{missing_count} of {len(series)} values are missing "
                        f"({missing_pct:.1%})."
                    ),
                )
            )

        if type_errors:
            issues.append(
                Issue(
                    code="type_error",
                    severity="high",
                    column=name,
                    count=type_errors,
                    examples=_value_examples(series, bad_mask, max_examples),
                    message=(
                        f"{type_errors} non-missing values could not be parsed as {kind}."
                    ),
                )
            )

        if int(outlier_mask.sum()):
            issues.append(
                Issue(
                    code="outlier",
                    severity="medium",
                    column=name,
                    count=int(outlier_mask.sum()),
                    examples=_value_examples(series, outlier_mask, max_examples),
                    message=(
                        f"{int(outlier_mask.sum())} values fall outside the "
                        f"{outlier_factor:g} x IQR fence."
                    ),
                )
            )

    duplicate_row_mask = df.duplicated(keep=False)
    duplicate_rows = int(duplicate_row_mask.sum())
    if duplicate_rows:
        issues.append(
            Issue(
                code="duplicate_rows",
                severity="medium",
                count=duplicate_rows,
                examples=_row_examples(df, duplicate_row_mask, max_examples),
                message=f"{duplicate_rows} rows belong to a duplicate-row group.",
            )
        )

    if duplicate_columns:
        duplicated_names = sorted(
            {str(name) for name, duplicated in zip(df.columns, df.columns.duplicated()) if duplicated}
        )
        issues.append(
            Issue(
                code="duplicate_columns",
                severity="high",
                count=duplicate_columns,
                message=(
                    f"{duplicate_columns} duplicate column name(s): "
                    + ", ".join(duplicated_names)
                ),
            )
        )

    if key_columns:
        key_columns = list(key_columns)
        actual_by_name = {str(column): column for column in df.columns}
        absent_keys = [str(name) for name in key_columns if str(name) not in actual_by_name]
        if absent_keys:
            issues.append(
                Issue(
                    code="missing_key",
                    severity="high",
                    count=len(absent_keys),
                    message="Key column(s) not found: " + ", ".join(absent_keys),
                )
            )
        else:
            actual_keys = [actual_by_name[str(name)] for name in key_columns]
            key_mask = df.duplicated(subset=actual_keys, keep=False)
            key_duplicates = int(key_mask.sum())
            if key_duplicates:
                issues.append(
                    Issue(
                        code="duplicate_key",
                        severity="high",
                        column=", ".join(str(name) for name in key_columns),
                        count=key_duplicates,
                        examples=_row_examples(
                            df,
                            key_mask,
                            max_examples,
                            columns=actual_keys,
                        ),
                        message=(
                            f"{key_duplicates} rows share a key across "
                            + ", ".join(str(name) for name in key_columns)
                            + "."
                        ),
                    )
                )

    drift = compare_schema(df, expected_schema) if expected_schema is not None else None
    if drift is not None and drift.has_drift:
        parts: list[str] = []
        if drift.missing_columns:
            parts.append(f"{len(drift.missing_columns)} expected column(s) missing")
        if drift.extra_columns:
            parts.append(f"{len(drift.extra_columns)} unexpected column(s) present")
        if drift.type_changes:
            parts.append(f"{len(drift.type_changes)} type change(s)")
        issues.append(
            Issue(
                code="schema_drift",
                severity="high" if drift.missing_columns or drift.extra_columns else "medium",
                count=len(drift.missing_columns) + len(drift.extra_columns) + len(drift.type_changes),
                message="; ".join(parts) + ".",
            )
        )

    if len(df) == 0:
        issues.append(
            Issue(
                code="empty_table",
                severity="high",
                count=0,
                message="The table has no rows.",
            )
        )

    issues.sort(key=lambda issue: (SEVERITY_ORDER.get(issue.severity, 9), issue.code, issue.column or ""))

    return AuditReport(
        n_rows=int(len(df)),
        n_columns=int(len(df.columns)),
        columns=column_profiles,
        issues=issues,
        duplicate_rows=duplicate_rows,
        duplicate_columns=duplicate_columns,
        schema_drift=drift,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        source=source,
    )
