"""Verify all imported customer histories against the fitted behaviour export."""

import sys
from itertools import groupby
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.behaviour import model_features, training_profiles
from backend.db import all_rows, one, transaction
from backend.evidence import LINES
from model.inference import predict_cluster


def main():
    expected = training_profiles().set_index("CustomerID")
    with transaction() as cur:
        reference = one(cur, "SELECT MAX(occurred_at) AS at FROM invoice_lines")["at"]
        rows = all_rows(cur, LINES + " ORDER BY i.customer_id,l.occurred_at,l.line_id")
    verified = 0
    for customer_id, group in groupby(rows, key=lambda r: r["customer_id"]):
        values = model_features(list(group), reference)
        row = expected.loc[customer_id]
        for key, value in values.items():
            if value is None:
                assert pd.isna(row[key]), (customer_id, key)
            else:
                assert abs(row[key] - value) < 1e-8, (customer_id, key)
        assert predict_cluster(values) == row["segment"], customer_id
        verified += 1
    assert verified == len(expected)
    print(f"PASS  All six features and fitted segments match for {verified:,} customers.")


if __name__ == "__main__":
    main()
