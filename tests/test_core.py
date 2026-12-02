from __future__ import annotations

import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dq_auditor import profile, render_html, schema_from_dataframe  # noqa: E402
from dq_auditor.cli import main as cli_main  # noqa: E402


class MissingnessTests(unittest.TestCase):
    def test_missing_tokens_are_excluded_from_numeric_parsing(self) -> None:
        table = pd.DataFrame(
            {"value": ["1,200", "-", "₦2,500", "N/A", "  ", "3.5"]}
        )

        report = profile(table, missing_threshold=0)
        column = report.columns["value"]

        self.assertEqual(column.kind, "numeric")
        self.assertEqual(column.missing, 3)
        self.assertEqual(column.type_errors, 0)
        self.assertEqual(column.minimum, 3.5)
        self.assertEqual(column.maximum, 2500.0)

    def test_missingness_issue_respects_threshold(self) -> None:
        table = pd.DataFrame({"value": ["1", "", "", "4"]})

        quiet = profile(table, missing_threshold=0.6)
        loud = profile(table, missing_threshold=0.1)

        self.assertFalse(any(issue.code == "missing_values" for issue in quiet.issues))
        self.assertTrue(any(issue.code == "missing_values" for issue in loud.issues))


class ParsingTests(unittest.TestCase):
    def test_currency_parentheses_and_percent_are_cleaned(self) -> None:
        table = pd.DataFrame({"value": ["(1,200)", "12.5%", "$2,000"]})

        column = profile(table).columns["value"]

        self.assertEqual(column.minimum, -1200.0)
        self.assertEqual(column.median, 12.5)
        self.assertEqual(column.maximum, 2000.0)

    def test_type_error_is_flagged(self) -> None:
        table = pd.DataFrame({"amount": ["10", "20", "abc", "-", "30"]})

        report = profile(table, expected_schema={"amount": "numeric"})
        column = report.columns["amount"]

        self.assertEqual(column.type_errors, 1)
        self.assertTrue(
            any(issue.code == "type_error" and issue.column == "amount" for issue in report.issues)
        )

    def test_datetime_type_error_is_flagged(self) -> None:
        table = pd.DataFrame({"date": ["2024-01-01", "not-a-date", "2024-02-01"]})

        report = profile(table, expected_schema={"date": "datetime"})

        self.assertEqual(report.columns["date"].type_errors, 1)


class DuplicateTests(unittest.TestCase):
    def test_duplicate_rows_and_keys(self) -> None:
        table = pd.DataFrame(
            {"id": ["A", "A", "B"], "value": ["x", "x", "y"]}
        )

        report = profile(table, key_columns=["id"])

        self.assertEqual(report.duplicate_rows, 2)
        self.assertTrue(any(issue.code == "duplicate_rows" for issue in report.issues))
        self.assertTrue(any(issue.code == "duplicate_key" for issue in report.issues))

    def test_duplicate_columns_are_reported(self) -> None:
        table = pd.DataFrame([[1, 2], [3, 4]], columns=["a", "a"])

        report = profile(table)

        self.assertEqual(report.duplicate_columns, 1)
        self.assertTrue(any(issue.code == "duplicate_columns" for issue in report.issues))

    def test_missing_key_is_reported(self) -> None:
        table = pd.DataFrame({"id": ["A", "B"]})

        report = profile(table, key_columns=["missing_key"])

        self.assertTrue(any(issue.code == "missing_key" for issue in report.issues))


class OutlierTests(unittest.TestCase):
    def test_iqr_outlier_is_flagged(self) -> None:
        table = pd.DataFrame({"x": [1, 2, 3, 4, 5, 1000]})

        report = profile(table)

        self.assertEqual(report.columns["x"].outliers, 1)
        self.assertTrue(any(issue.code == "outlier" for issue in report.issues))


class SchemaTests(unittest.TestCase):
    def test_missing_and_extra_columns_are_reported(self) -> None:
        baseline = pd.DataFrame({"a": ["1"], "b": ["x"], "c": ["2.0"]})
        current = pd.DataFrame({"a": ["1"], "b": ["x"], "d": ["3"]})

        report = profile(current, expected_schema=schema_from_dataframe(baseline))
        drift = report.schema_drift

        self.assertIsNotNone(drift)
        self.assertEqual(drift.missing_columns, ("c",))
        self.assertEqual(drift.extra_columns, ("d",))
        self.assertTrue(any(issue.code == "schema_drift" for issue in report.issues))

    def test_type_change_is_reported(self) -> None:
        baseline = pd.DataFrame({"amount": ["1", "2", "3", "4"]})
        current = pd.DataFrame({"amount": ["1", "x", "y", "z"]})

        report = profile(current, expected_schema=schema_from_dataframe(baseline))

        self.assertIsNotNone(report.schema_drift)
        self.assertIn(("amount", "numeric", "text"), report.schema_drift.type_changes)


class ReportTests(unittest.TestCase):
    def test_html_is_escaped(self) -> None:
        table = pd.DataFrame({"<b>": ["<script>alert(1)</script>"]})

        html = render_html(profile(table), title="Audit <x>", source="test")

        self.assertIn("&lt;b&gt;", html)
        self.assertIn("Audit &lt;x&gt;", html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_cli_writes_report(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            csv_path = root / "input.csv"
            html_path = root / "audit.html"
            csv_path.write_text("amount\n10\n20\nabc\n", encoding="utf-8")

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                exit_code = cli_main(
                    [
                        str(csv_path),
                        "--out",
                        str(html_path),
                        "--title",
                        "Test audit",
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertTrue(html_path.exists())
            self.assertIn("Test audit", html_path.read_text(encoding="utf-8"))
            self.assertIn("Audited 3 rows", output.getvalue())


if __name__ == "__main__":
    unittest.main()
