import unittest
from datetime import datetime, timedelta

from backend.evidence import build_evidence, match_lines

NOW = datetime(2011, 1, 18, 10, 17)


def row(line_id, kind, minute=0, invoice=None, stock="A", qty=2):
    return dict(
        line_id=line_id,
        invoice_type=kind,
        invoice_no=invoice or str(line_id),
        stock_code=stock,
        quantity=qty if kind == "Sale" else -qty,
        occurred_at=NOW + timedelta(minutes=minute),
    )


class EvidenceTests(unittest.TestCase):
    def test_stock_code_differs(self):
        self.assertFalse(match_lines([row(1, "Sale", -2), row(2, "Cancellation", stock="B")]))

    def test_stock_case_folded(self):
        self.assertIn(
            2, match_lines([row(1, "Sale", -2, stock="abc"), row(2, "Cancellation", stock="ABC")])
        )

    def test_one_sale_one_cancellation(self):
        pairs = match_lines([row(1, "Sale", -3), row(2, "Cancellation"), row(3, "Cancellation", 1)])
        self.assertIn(2, pairs)
        self.assertNotIn(3, pairs)

    def test_closest_sale(self):
        pairs = match_lines([row(1, "Sale", -10), row(2, "Sale", -2), row(3, "Cancellation")])
        self.assertEqual(pairs[3]["sale"]["line_id"], 2)

    def test_different_quantity(self):
        self.assertFalse(match_lines([row(1, "Sale", -2), row(2, "Cancellation", qty=3)]))

    def test_high(self):
        self.assertEqual(
            build_evidence([row(1, "Sale", -2), row(2, "Cancellation")])["priority"], "High"
        )

    def test_medium(self):
        lines = [row(1, "Cancellation", -3), row(2, "Cancellation", 0)]
        self.assertEqual(build_evidence(lines)["priority"], "Medium")

    def test_same_invoice_is_low(self):
        lines = [row(1, "Cancellation", -3, invoice="C"), row(2, "Cancellation", 0, invoice="C")]
        self.assertEqual(build_evidence(lines)["priority"], "Low")

    def test_isolated_low(self):
        self.assertEqual(build_evidence([row(1, "Cancellation")])["priority"], "Low")

    def test_no_cancellation_manual(self):
        evidence = build_evidence([row(1, "Sale")])
        self.assertEqual(evidence["priority"], "Low")
        self.assertIn("Manual review", evidence["rule"])

    def test_foreign_cancellation_rejected(self):
        with self.assertRaises(ValueError):
            build_evidence([row(1, "Cancellation")], cancellation_id=99)
