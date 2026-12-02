from __future__ import annotations

from pathlib import Path
import sys
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dq_auditor import profile, read_csv_table, schema_from_dataframe  # noqa: E402


class CbnExampleTests(unittest.TestCase):
    def test_pre2014_profile(self) -> None:
        table = read_csv_table(PROJECT_ROOT / "data" / "cbn_sectoral_credit_pre2014.csv")

        report = profile(table, key_columns=["period"])
        codes = [issue.code for issue in report.issues]

        self.assertEqual(report.n_rows, 33)
        self.assertEqual(report.n_columns, 16)
        self.assertEqual(codes.count("missing_values"), 9)
        self.assertEqual(codes.count("outlier"), 9)
        self.assertNotIn("duplicate_key", codes)

    def test_post2014_schema_drift(self) -> None:
        baseline = read_csv_table(
            PROJECT_ROOT / "data" / "cbn_sectoral_credit_pre2014.csv"
        )
        current = read_csv_table(
            PROJECT_ROOT / "data" / "cbn_sectoral_credit_2014plus.csv"
        )

        report = profile(
            current,
            expected_schema=schema_from_dataframe(baseline),
            key_columns=["period"],
        )

        self.assertEqual(report.n_rows, 28)
        self.assertIsNotNone(report.schema_drift)
        self.assertEqual(len(report.schema_drift.missing_columns), 11)
        self.assertEqual(len(report.schema_drift.extra_columns), 11)
        self.assertIn(("period", "numeric", "text"), report.schema_drift.type_changes)
        self.assertTrue(any(issue.code == "duplicate_key" for issue in report.issues))
        self.assertTrue(any(issue.code == "type_error" for issue in report.issues))


if __name__ == "__main__":
    unittest.main()
