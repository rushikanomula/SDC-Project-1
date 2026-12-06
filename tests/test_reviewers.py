"""Self-reported attribution validation, event snapshots and additive migration checks."""

import re
import unittest
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app import app
from backend import migrations, reviews


class ReviewerValidationTests(unittest.TestCase):
    def test_name_trimmed_and_role_recorded(self):
        data = reviews.NewReview(
            customer_id=12346, reviewer_name="  Asha  ", reviewer_role="Analyst"
        )
        self.assertEqual(reviews.reviewer_values(data), ("Asha", "Analyst"))

    def test_blank_name_is_optional(self):
        self.assertIsNone(reviews.NewReview(customer_id=12346, reviewer_name="   ").reviewer_name)

    def test_maximum_name_accepted(self):
        self.assertEqual(
            len(reviews.NewReview(customer_id=1, reviewer_name="a" * 80).reviewer_name), 80
        )

    def test_long_name_rejected_before_database(self):
        with patch.object(reviews, "transaction") as transaction:
            response = TestClient(app).post(
                "/api/reviews", json={"customer_id": 12346, "reviewer_name": "x" * 90}
            )
        self.assertEqual(response.status_code, 422)
        self.assertIn("Reviewer name must be at most 80 characters", response.text)
        transaction.assert_not_called()

    def test_role_is_only_one_of_three_labels(self):
        response = TestClient(app).post(
            "/api/reviews", json={"customer_id": 12346, "reviewer_role": "Supervisor"}
        )
        self.assertEqual(response.status_code, 422)

    def test_omitted_labels_preserve_current_values(self):
        data = reviews.Note(note="Checked")
        self.assertEqual(
            reviews.reviewer_values(
                data, {"reviewer_name": "Asha", "reviewer_role": "Review lead"}
            ),
            ("Asha", "Review lead"),
        )

    def test_explicit_empty_label_clears_value(self):
        data = reviews.Note(note="Checked", reviewer_name="", reviewer_role=None)
        self.assertEqual(
            reviews.reviewer_values(data, {"reviewer_name": "Asha", "reviewer_role": "Analyst"}),
            (None, None),
        )


class ReviewerEventTests(unittest.TestCase):
    def setUp(self):
        self.cur = MagicMock(lastrowid=42)
        self.row = dict(
            review_id=42,
            customer_id=12346,
            status="Pending",
            decision=None,
            disposition=None,
            updated_at=datetime(2026, 1, 1),
            open_since=datetime(2026, 1, 1),
            closed_at=None,
            open_seconds=0,
            archived_at=None,
            reviewer_name="Asha",
            reviewer_role="Analyst",
        )

    @contextmanager
    def transaction(self):
        yield self.cur

    def event_values(self):
        matches = [
            args
            for args, _ in self.cur.execute.call_args_list
            if "INSERT INTO review_events" in args[0]
        ]
        self.assertEqual(len(matches), 1)
        sql, values = matches[0]
        self.assertIn("reviewer_name,reviewer_role", sql)
        return values

    def test_open_records_name_in_review_and_event(self):
        def saved_detail(cur, rid):
            event = self.event_values()
            return {
                "review_id": rid,
                "history": [{"reviewer_name": event[-2], "reviewer_role": event[-1]}],
            }

        with patch.object(reviews, "transaction", self.transaction), patch.object(
            reviews, "customer_or_404"
        ), patch.object(reviews, "customer_lines", return_value=[]), patch.object(
            reviews, "detail", side_effect=saved_detail
        ):
            response = TestClient(app).post(
                "/api/reviews",
                json={
                    "customer_id": 12346,
                    "reviewer_name": " Asha ",
                    "reviewer_role": "Store operations",
                },
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json()["history"][0],
            {"reviewer_name": "Asha", "reviewer_role": "Store operations"},
        )
        inserts = [a for a, _ in self.cur.execute.call_args_list if "INSERT INTO reviews" in a[0]]
        self.assertEqual(inserts[0][1][-2:], ("Asha", "Store operations"))

    def test_note_snapshots_current_labels(self):
        with patch.object(reviews, "transaction", self.transaction), patch.object(
            reviews, "editable", return_value=self.row
        ), patch.object(reviews, "detail", return_value={}):
            reviews.add_note(42, reviews.Note(note="Checked the evidence"))
        self.assertEqual(self.event_values()[-2:], ("Asha", "Analyst"))

    def test_decision_snapshots_entered_labels(self):
        with patch.object(reviews, "transaction", self.transaction), patch.object(
            reviews, "editable", return_value=self.row
        ), patch.object(reviews, "one", return_value={"at": datetime(2026, 1, 2)}), patch.object(
            reviews, "detail", return_value={}
        ):
            reviews.update_review(
                42,
                reviews.ReviewEdit(
                    expected_update=self.row["updated_at"].isoformat(),
                    status="Investigating",
                    decision="Needs follow-up",
                    reviewer_name="Bina",
                    reviewer_role="Review lead",
                ),
            )
        self.assertEqual(self.event_values()[-2:], ("Bina", "Review lead"))

    def test_archive_snapshots_labels(self):
        self.row.update(status="Closed", disposition="Benign mistake")
        with patch.object(reviews, "transaction", self.transaction), patch.object(
            reviews, "review_or_404", return_value=self.row
        ), patch.object(reviews, "latest_segment", return_value=None), patch.object(
            reviews, "detail", return_value={}
        ):
            reviews.archive_review(
                42, reviews.Version(expected_update=self.row["updated_at"].isoformat())
            )
        self.assertEqual(self.event_values()[-2:], ("Asha", "Analyst"))

    def test_labels_alone_create_history_event(self):
        with patch.object(reviews, "transaction", self.transaction), patch.object(
            reviews, "editable", return_value=self.row
        ), patch.object(reviews, "one", return_value={"at": datetime(2026, 1, 2)}), patch.object(
            reviews, "detail", return_value={}
        ):
            reviews.update_review(
                42,
                reviews.ReviewEdit(
                    expected_update=self.row["updated_at"].isoformat(),
                    status="Pending",
                    reviewer_name="Bina",
                ),
            )
        self.assertEqual(self.event_values()[-2:], ("Bina", "Analyst"))


class MigrationCursor:
    """Small metadata cursor that applies additive DDL to its column inventory."""

    def __init__(self):
        self.columns = {
            (t, "analyst_id"): "int unsigned"
            for t in (
                "reviews",
                "review_events",
                "review_note_revisions",
                "ml_reports",
                "pattern_comparisons",
            )
        }
        self.columns.update(
            {
                ("reviews", k): "existing"
                for k in (
                    "disposition",
                    "open_seconds",
                    "open_since",
                    "closed_at",
                    "archived_at",
                    "archived_model",
                    "return_details",
                )
            }
        )
        self.columns[("review_events", "disposition")] = "existing"
        self.columns[("review_events", "event_type")] = (
            "enum('Opened','Updated','Note added','Archived')"
        )
        self.ddl = []
        self.rows = []
        self.checks = {}

    def execute(self, sql, params=()):
        if "information_schema.columns" in sql:
            self.rows = [(t, c, v) for (t, c), v in self.columns.items()]
        elif "information_schema.triggers" in sql:
            self.rows = [(1,)]
        elif "information_schema.CHECK_CONSTRAINTS" in sql:
            self.rows = list(self.checks.items())
        elif "referential_constraints" in sql:
            self.rows = []
        elif "SHOW INDEX" in sql:
            self.rows = [(1,)]
        elif sql.startswith("ALTER TABLE"):
            self.ddl.append(sql)
            table = sql.split()[2]
            if " DROP CHECK " in sql:
                del self.checks[sql.split("`")[1]]
            for field, dtype in re.findall(r"ADD COLUMN (\w+) ([^,]+)", sql):
                if (table, field) in self.columns:
                    raise AssertionError("Duplicate ADD COLUMN")
                self.columns[(table, field)] = dtype
        else:
            raise AssertionError(f"Unexpected migration SQL: {sql}")

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0]


class ReviewerMigrationTests(unittest.TestCase):
    def test_upgrade_twice_adds_only_missing_reviewer_columns(self):
        cursor = MigrationCursor()
        migrations.upgrade(cursor)
        first = list(cursor.ddl)
        self.assertEqual(len(first), 2)
        migrations.upgrade(cursor)
        self.assertEqual(cursor.ddl, first)
        for table in ("reviews", "review_events"):
            self.assertIn((table, "reviewer_name"), cursor.columns)
            self.assertIn((table, "reviewer_role"), cursor.columns)
        self.assertFalse(any("DROP" in sql for sql in cursor.ddl))

    def test_upgrade_removes_only_the_legacy_cluster_check_once(self):
        cursor = MigrationCursor()
        cursor.checks = {
            "ml_reports_chk_1": "(`cluster_label` in (0,1))",
            "positive_frequency": "(`frequency` > 0)",
        }
        migrations.upgrade(cursor)
        migrations.upgrade(cursor)
        self.assertEqual(set(cursor.checks), {"positive_frequency"})
        self.assertEqual(
            cursor.ddl.count("ALTER TABLE ml_reports DROP CHECK `ml_reports_chk_1`"), 1
        )
