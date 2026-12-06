import io
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from backend.evidence import match_lines
from backend.uploads import COLUMNS, read_rows
from model.behaviour import FEATURES
from model.inference import artifacts, predict_cluster


def parse(*dates):
    header = ",".join(COLUMNS)
    rows = [f"A{i},S,Item,1,{d},1,12346,UK" for i, d in enumerate(dates)]
    return [
        r[5].date().isoformat()
        for r in read_rows(io.StringIO("\n".join([header, *rows])), dict(rows=0, anonymous=0))
    ]


class AuditTests(unittest.TestCase):
    def test_dates(self):
        assert parse("12/1/2010 8:26", "1/18/2011 10:17") == ["2010-12-01", "2011-01-18"]
        assert parse("18/1/2011 10:17") == ["2011-01-18"]
        assert parse("2011-01-18T10:17") == ["2011-01-18"]
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            parse("12/1/2010 8:26")

    def test_evidence(self):
        for minutes, stock, matched in [
            (59, "A", True),
            (60, "A", True),
            (61, "A", False),
            (1, "B", False),
        ]:
            sale = dict(
                line_id=1,
                stock_code="A",
                quantity=2,
                invoice_type="Sale",
                occurred_at=datetime(2011, 1, 1),
            )
            cancel = dict(
                sale,
                line_id=2,
                stock_code=stock,
                quantity=-2,
                invoice_type="Cancellation",
                occurred_at=sale["occurred_at"] + timedelta(minutes=minutes),
            )
            assert bool(match_lines([sale, cancel])) == matched

    def test_all_exported_assignments(self):
        root = Path(__file__).resolve().parents[1] / "model"
        data = pd.read_csv(root / "behaviour_customers.csv")
        _, metrics = artifacts()
        actual = [predict_cluster(row) for row in data[FEATURES].to_dict("records")]
        assert actual == data.segment.tolist()
        assert metrics["held_out"]["customers"] == sum(metrics["held_out"]["sizes"])
        assert all(metrics["held_out"]["sizes"])
        assert min(metrics["sizes"].values()) >= 0.02 * len(data)
        assert metrics["selected"]["ARI"] >= 0.8
