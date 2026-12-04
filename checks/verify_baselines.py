"""Compare every original MySQL feature vector and cluster with the supplied training export."""

import sys
from decimal import Decimal
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.db import ROOT, all_rows, transaction
from backend.model_client import FEATURES, fitted


def main():
    original = pd.read_csv(ROOT / "data/KMeans_Customer_Segments.csv").set_index("CustomerID")
    with transaction() as cur:
        rows = all_rows(
            cur,
            """SELECT i.customer_id,TIMESTAMPDIFF(DAY,MAX(l.occurred_at),ref.at) AS Recency,
                            COUNT(DISTINCT i.invoice_no) AS Frequency,SUM(GREATEST(l.quantity*l.unit_price,0)) AS Monetary,
                            SUM(GREATEST(-l.quantity,0)) AS ReturnQuantity
                            FROM invoices i JOIN invoice_lines l USING(invoice_id)
                            CROSS JOIN (SELECT MAX(occurred_at) AS at FROM invoice_lines) ref
                            GROUP BY i.customer_id,ref.at ORDER BY i.customer_id""",
        )
    frame = pd.DataFrame(rows).set_index("customer_id")
    expected = original.loc[frame.index]
    assert len(frame) == len(original)
    for key in FEATURES:
        if key == "Monetary":
            assert all(
                abs(Decimal(str(a)) - Decimal(str(b))) < Decimal("0.00005")
                for a, b in zip(frame[key], expected[key])
            )
        else:
            assert (frame[key].astype(int) == expected[key].astype(int)).all(), key
    scaler, model = fitted()
    actual = model.predict(scaler.transform(frame[list(FEATURES)].astype(float)))
    assert (actual == expected["Cluster"]).all()
    print(
        f"PASS  All four features and fitted cluster assignments match for {len(frame):,} customers."
    )


if __name__ == "__main__":
    main()
