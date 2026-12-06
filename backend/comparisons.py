"""Replay customer profiles at an invoice timestamp using the fitted model."""

import json
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator

from .behaviour import explain, model_features
from .customers import Input, customer_or_404
from .db import all_rows, one, pack, transaction
from .evidence import build_evidence, customer_lines
from .model_client import predict

router = APIRouter(prefix="/api/customers")


class NewComparison(Input):
    invoice: str = Field(min_length=1, max_length=32)
    at: datetime

    @field_validator("at")
    @classmethod
    def recorded_timestamp(cls, value):
        if value.tzinfo is not None:
            raise ValueError("Use the recorded invoice timestamp without a timezone offset.")
        return value


@router.get("/{cid}/comparisons")
def comparison_history(cid: int):
    with transaction() as cur:
        customer_or_404(cur, cid)
        events = all_rows(
            cur,
            """SELECT DISTINCT i.invoice_no,l.occurred_at FROM invoices i
                JOIN invoice_lines l USING(invoice_id) WHERE i.customer_id=%s AND i.invoice_type='Cancellation'
                ORDER BY l.occurred_at DESC,i.invoice_no""",
            (cid,),
        )
        records = all_rows(
            cur,
            """SELECT comparison_id,saved_at,result FROM pattern_comparisons
                WHERE customer_id=%s ORDER BY saved_at DESC,comparison_id DESC""",
            (cid,),
        )
        return {
            "events": events,
            "items": [
                dict(
                    json.loads(row["result"]),
                    comparison_id=row["comparison_id"],
                    saved_at=row["saved_at"],
                )
                for row in records
            ],
        }


def profile_at(cur, cid, at, invoice=None):
    cutoff = (
        "(l.occurred_at < %s OR (l.occurred_at = %s AND i.invoice_no = %s))"
        if invoice
        else "l.occurred_at < %s"
    )
    params = (cid, at, at, invoice) if invoice else (cid, at)
    row = one(
        cur,
        f"""SELECT MAX(l.occurred_at) AS latest,COUNT(DISTINCT i.invoice_no) AS frequency,
            SUM(GREATEST(l.quantity*l.unit_price,0)) AS monetary,SUM(GREATEST(-l.quantity,0)) AS cancelled
            FROM invoices i JOIN invoice_lines l USING(invoice_id)
            WHERE i.customer_id=%s AND {cutoff}""",
        params,
    )
    if not row["frequency"]:
        return None
    return {
        "Recency": (at - row["latest"]).days,
        "Frequency": row["frequency"],
        "Monetary": float(row["monetary"]),
        "ReturnQuantity": int(row["cancelled"]),
    }


@router.post("/{cid}/comparisons", status_code=201)
def compare(cid: int, data: NewComparison):
    invoice, at = data.invoice, data.at
    with transaction() as cur:
        row = one(
            cur,
            """SELECT l.occurred_at FROM invoices i JOIN invoice_lines l USING(invoice_id)
                WHERE i.customer_id=%s AND i.invoice_type='Cancellation' AND i.invoice_no=%s
                AND l.occurred_at=%s LIMIT 1""",
            (cid, invoice, at),
        )
        if not row:
            raise HTTPException(422, "Choose a cancellation from this customer's history.")
        instant = row["occurred_at"]
        before = profile_at(cur, cid, instant)
        after = profile_at(cur, cid, instant, invoice)
        lines = [
            line
            for line in customer_lines(cur, cid)
            if line["occurred_at"] < instant
            or (line["occurred_at"] == instant and line["invoice_no"] == invoice)
        ]
        selected = next(
            line
            for line in lines
            if line["occurred_at"] == instant and line["invoice_no"] == invoice
        )
        evidence = build_evidence(lines, selected["line_id"])
        earlier = [line for line in lines if line["occurred_at"] < instant]

    result = {
        "behaviour": {"before": None, "after": None},
        "evidence": evidence,
        "invoice_no": invoice,
        "occurred_at": instant.isoformat(),
        "before": None,
        "after": None,
    }
    for key, totals, records in (("before", before, earlier), ("after", after, lines)):
        if totals is not None:
            inputs = model_features(records, instant)
            cluster, source, version = predict(inputs)
            details = explain(inputs, cluster)
            details["cancelled_value"] = float(
                sum(-r["quantity"] * r["unit_price"] for r in records if r["quantity"] < 0)
            )
            result["behaviour"][key] = details
            result[key] = {
                "inputs": totals,
                "model_inputs": inputs,
                "cluster": cluster,
                "source": source,
                "version": version,
            }
    with transaction() as cur:
        cur.execute(
            "INSERT INTO pattern_comparisons(customer_id,result) VALUES (%s,%s)",
            (cid, pack(result)),
        )
        result["comparison_id"] = cur.lastrowid
        return result
