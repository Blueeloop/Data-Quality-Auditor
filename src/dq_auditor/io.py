"""Input helpers."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def read_csv_table(path: str | Path) -> pd.DataFrame:
    """Read a CSV as strings so the auditor sees the original tokens."""

    return pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )
