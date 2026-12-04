"""Website contracts and workflow summaries without a MySQL server."""

import csv
import io
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app import app
from backend import comparisons, insights, reviews
from backend.evidence import match_lines

NOW = datetime(2011, 1, 18, 10, 17)


def line(lid, cid, kind, delta=0):
    return dict(
        line_id=lid,
        customer_id=cid,
        invoice_type=kind,
        stock_code="A",
        quantity=2 if kind == "Sale" else -2,
        occurred_at=NOW + timedelta(minutes=delta),
    )


class RuleWindowTests(unittest.TestCase):
    def test_configurable_window_boundary(self):
        rows = [line(1, 1, "Sale", -16), line(2, 1, "Cancellation")]
        self.assertFalse(match_lines(rows, window=timedelta(minutes=15)))
        self.assertTrue(match_lines(rows, window=timedelta(minutes=16)))
        self.assertEqual(match_lines(rows), match_lines(rows, window=timedelta(minutes=60)))

    def test_different_customers_never_match(self):
        self.assertFalse(match_lines([line(1, 1, "Sale", -1), line(2, 2, "Cancellation")]))

    def test_negative_window_rejected(self):
        with self.assertRaises(ValueError):
            match_lines([], window=timedelta(minutes=-1))

    def test_summary_counts_pair_once_and_keeps_range(self):
        rows = [
            line(1, 1, "Sale", -16),
            line(2, 1, "Cancellation"),
            line(3, 2, "Sale", -1),
            line(4, 3, "Cancellation"),
        ]
        counts = insights.sensitivity_counts(rows, NOW, NOW + timedelta(days=1))
        self.assertEqual(counts[0], {"minutes": 15, "pairs": 0, "customers": 0})
        self.assertEqual(counts[1], {"minutes": 30, "pairs": 1, "customers": 1})
        self.assertTrue(all(row["pairs"] <= 1 for row in counts))

    def test_summary_excludes_cancellation_before_range(self):
        rows = [line(1, 1, "Sale", -2), line(2, 1, "Cancellation", -1)]
        self.assertTrue(
            all(
                row["pairs"] == 0
                for row in insights.sensitivity_counts(rows, NOW, NOW + timedelta(days=1))
            )
        )


class ReviewTimingTests(unittest.TestCase):
    def test_median_grouped_by_priority_and_disposition(self):
        rows = [
            dict(priority="High", disposition="Product issue", open_seconds=s)
            for s in (3600, 7200, 36000)
        ]
        rows.append(dict(priority="Low", disposition="No action", open_seconds=1800))
        result = insights.review_timing(rows)
        self.assertEqual(
            result[0], dict(priority="High", disposition="Product issue", count=3, median_hours=2.0)
        )
        self.assertEqual(result[1]["median_hours"], 0.5)

    def test_no_closed_reviews(self):
        self.assertEqual(insights.review_timing([]), [])


class ComparisonContractTests(unittest.TestCase):
    def test_missing_json_body_rejected(self):
        response = TestClient(app).post(
            "/api/customers/12346/comparisons?invoice=C541433&at=2011-01-18T10:17:00"
        )
        self.assertEqual(response.status_code, 422)

    def test_invalid_timestamp_rejected_without_database(self):
        with patch.object(comparisons, "transaction") as transaction:
            response = TestClient(app).post(
                "/api/customers/12346/comparisons", json=dict(invoice="C541433", at="invalid")
            )
        self.assertEqual(response.status_code, 422)
        transaction.assert_not_called()

    def test_timezone_offset_rejected(self):
        response = TestClient(app).post(
            "/api/customers/12346/comparisons",
            json=dict(invoice="C541433", at="2011-01-18T10:17:00Z"),
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("recorded invoice timestamp", response.text)

    def test_valid_json_reaches_cancellation_validation(self):
        @contextmanager
        def transaction():
            yield MagicMock()

        with patch.object(comparisons, "transaction", transaction), patch.object(
            comparisons, "one", return_value=None
        ) as query:
            response = TestClient(app).post(
                "/api/customers/12346/comparisons",
                json=dict(invoice="C541433", at="2011-01-18T10:17:00"),
            )
        self.assertEqual(response.status_code, 422)
        self.assertIn("Choose a cancellation", response.text)
        self.assertEqual(query.call_args.args[2], (12346, "C541433", NOW))


class CsvExportTests(unittest.TestCase):
    def test_csv_route_exports_matching_filters_and_escapes_formulas(self):
        @contextmanager
        def transaction():
            yield MagicMock()

        rows = [
            dict(
                review_id=1,
                customer_id=12346,
                priority="High",
                status="Pending",
                reviewer_name="=1+1",
                reason='A, "quoted" reason\nsecond line',
            )
        ]
        with patch.object(reviews, "transaction", transaction), patch.object(
            reviews, "all_rows", return_value=rows
        ) as query:
            response = TestClient(app).get(
                "/api/reviews/export.csv?q=12346&priority=High&status=Pending&scope=active"
            )
        self.assertEqual(response.status_code, 200)
        data = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(data[0]["reviewer_name"], "'=1+1")
        self.assertEqual(data[0]["reason"], rows[0]["reason"])
        sql, params = query.call_args.args[1:]
        self.assertIn("archived_at IS NULL", sql)
        self.assertEqual(params[:2], ["Pending", "High"])
        self.assertIn("attachment", response.headers["content-disposition"])

    def test_spreadsheet_text_prefixes_and_numeric_values(self):
        for value in ("=SUM(A1)", "+1", "-1", "@formula", " \t=1"):
            self.assertEqual(reviews.csv_cell(value), "'" + value)
        self.assertEqual(reviews.csv_cell(-2), -2)

    def test_empty_export_keeps_headers(self):
        @contextmanager
        def transaction():
            yield MagicMock()

        with patch.object(reviews, "transaction", transaction), patch.object(
            reviews, "all_rows", return_value=[]
        ):
            response = TestClient(app).get("/api/reviews/export.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("reviewer_name", response.text)
        self.assertEqual(len(response.content.decode("utf-8-sig").splitlines()), 1)
