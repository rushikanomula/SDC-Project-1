"""Immutable features, evidence and cluster assignments. A re-analysis always inserts a new row."""

from fastapi import APIRouter, HTTPException

from .behaviour import explain, model_features
from .customers import customer_or_404
from .db import all_rows, one, pack, transaction, unpack
from .evidence import build_evidence, customer_lines
from .model_client import predict

router = APIRouter(prefix="/api")


def compute_features(cur, cid):
    # The behaviour trainer anchors every customer to the latest valid transaction in the whole population.
    reference = one(cur, "SELECT MAX(occurred_at) AS at FROM invoice_lines")["at"]
    row = one(
        cur,
        """SELECT MAX(l.occurred_at) AS latest, COUNT(DISTINCT i.invoice_no) AS frequency,
                     SUM(GREATEST(l.quantity*l.unit_price,0)) AS monetary,
                     SUM(GREATEST(-l.quantity,0)) AS cancelled_units
                     FROM invoices i JOIN invoice_lines l USING(invoice_id) WHERE i.customer_id=%s""",
        (cid,),
    )
    if not row["frequency"] or reference is None:
        raise HTTPException(
            422,
            "Analysis needs at least one saved invoice line with a date, quantity and unit price.",
        )
    return reference, {
        "Recency": (reference - row["latest"]).days,
        "Frequency": row["frequency"],
        "Monetary": float(row["monetary"]),
        "ReturnQuantity": int(row["cancelled_units"]),
    }


@router.get("/customers/{cid}/reports")
def list_reports(cid: int):
    with transaction() as cur:
        customer = customer_or_404(cur, cid)
        rows = all_rows(
            cur,
            "SELECT * FROM ml_reports WHERE customer_id=%s ORDER BY saved_at DESC,report_id DESC",
            (cid,),
        )
        cases = all_rows(
            cur,
            (
                "SELECT review_id,status,priority,reason,disposition,archived_at FROM reviews"
                "\n                              WHERE customer_id=%s ORDER BY (archived_at IS "
                "NOT NULL),updated_at DESC,review_id DESC"
            ),
            (cid,),
        )
        return {"customer": customer, "items": [unpack(r) for r in rows], "cases": cases}


@router.post("/customers/{cid}/analyze", status_code=201)
def analyze(cid: int):
    with transaction() as cur:
        customer_or_404(cur, cid)
        reference, features = compute_features(cur, cid)
        lines = customer_lines(cur, cid)
        evidence = build_evidence(lines)
        model_inputs = model_features(lines, reference)
    # Release the read transaction before a network call. Save only after a validated prediction.
    cluster, method, version = predict(model_inputs)
    evidence["behaviour"] = explain(model_inputs, cluster)
    with transaction() as cur:
        customer_or_404(cur, cid, True)
        cur.execute(
            (
                "INSERT INTO ml_reports "
                "(customer_id,recency_days,frequency,monetary,return_quantity,"
                "\n                     "
                "cluster_label,reference_at,model_version,method,evidence) VALUES "
                "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
            ),
            (
                cid,
                features["Recency"],
                features["Frequency"],
                features["Monetary"],
                features["ReturnQuantity"],
                cluster,
                reference,
                version,
                method,
                pack(evidence),
            ),
        )
        return unpack(one(cur, "SELECT * FROM ml_reports WHERE report_id=%s", (cur.lastrowid,)))


@router.delete("/reports/{report_id}")
def delete_report(report_id: int):
    with transaction() as cur:
        cur.execute("DELETE FROM ml_reports WHERE report_id=%s", (report_id,))
        if not cur.rowcount:
            raise HTTPException(404, "This report no longer exists.")
        return {"deleted": report_id}
