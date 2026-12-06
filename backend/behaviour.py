"""Versioned segment explanations and live analyst worklist."""

from functools import lru_cache
from itertools import groupby

import pandas as pd
from fastapi import APIRouter, Query

from model.behaviour import FEATURES, profile
from model.inference import MODEL_DIR, artifacts, distances

from .db import all_rows, one, transaction
from .evidence import LINES, build_evidence, match_lines

router = APIRouter(prefix="/api")


@lru_cache(maxsize=1)
def training_profiles():
    return pd.read_csv(MODEL_DIR / "behaviour_customers.csv")


def model_features(lines, reference):
    """Build the same six features used at training time."""
    frame = pd.DataFrame(lines).rename(
        columns={
            "invoice_no": "invoice",
            "stock_code": "stock",
            "quantity": "qty",
            "occurred_at": "time",
            "line_id": "line",
            "unit_price": "price",
        }
    )
    frame["cancel"] = frame.invoice_type.eq("Cancellation")
    frame["price"] = frame.price.astype(float)
    return {
        key: float(value) if pd.notna(value) else None
        for key, value in zip(FEATURES, profile(frame, reference))
    }


def explain(values, label):
    _, metrics = artifacts()
    training = training_profiles()
    ranks = {
        key: round(100 * training[key].dropna().le(v).mean(), 1) if v is not None else None
        for key, v in values.items()
    }
    return dict(
        version=metrics["version"],
        label=label,
        name=metrics["names"][str(label)],
        values=values,
        percentiles=ranks,
        medians=metrics["profiles"][str(label)],
        distances=sorted(distances(values).tolist())[:2],
    )


@router.get("/behaviour-model")
def metadata():
    _, metrics = artifacts()
    training = training_profiles()
    with transaction() as cur:
        current = one(
            cur,
            """SELECT AVG(frequency) AS frequency, AVG(value_rate) AS value_rate FROM
               (SELECT i.customer_id,COUNT(DISTINCT i.invoice_id) AS frequency,
                SUM(GREATEST(-l.quantity*l.unit_price,0)) /
                    NULLIF(SUM(GREATEST(l.quantity*l.unit_price,0)),0) AS value_rate
                FROM invoices i JOIN invoice_lines l USING(invoice_id) GROUP BY i.customer_id)
               profiles""",
        )
    drift = {
        key: dict(training=float(training[key].mean()), current=float(current[column] or 0))
        for key, column in (("Frequency", "frequency"), ("CancelledValueRate", "value_rate"))
    }
    return dict(metrics, drift=drift)


@lru_cache(maxsize=1)
def ledger_ranking(max_line):
    with transaction() as cur:
        rows = all_rows(
            cur,
            LINES
            + (
                " WHERE EXISTS (SELECT 1 FROM invoices c WHERE c.customer_id=i.customer_id AND "
                "c.invoice_type='Cancellation') ORDER BY i.customer_id,l.occurred_at,l.line_id"
            ),
        )
    items = []
    for cid, group in groupby(rows, key=lambda r: r["customer_id"]):
        lines = list(group)
        ev = build_evidence(lines)
        cancels = [r for r in lines if r["invoice_type"] == "Cancellation"]
        sales = [r for r in lines if r["invoice_type"] == "Sale"]
        items.append(
            dict(
                customer_id=cid,
                priority=ev["priority"],
                pairs=len(match_lines(lines)) // 2,
                value=float(sum(-r["quantity"] * r["unit_price"] for r in cancels)),
                sales_value=float(
                    sum(r["quantity"] * r["unit_price"] for r in sales if r["quantity"] > 0)
                ),
                sales_count=len({r["invoice_no"] for r in sales}),
                cancel_count=len({r["invoice_no"] for r in cancels}),
                sold_units=int(sum(r["quantity"] for r in sales if r["quantity"] > 0)),
                returned_units=int(sum(-r["quantity"] for r in cancels if r["quantity"] < 0)),
                rate=len({r["invoice_no"] for r in cancels})
                / len({r["invoice_no"] for r in lines}),
            )
        )
    return sorted(
        items,
        key=lambda r: (
            ["High", "Medium", "Low"].index(r["priority"]),
            -r["pairs"],
            -r["value"],
            -r["rate"],
            r["customer_id"],
        ),
    )


@router.get("/triage")
def triage(priority: str = "", page: int = Query(1, ge=1)):
    with transaction() as cur:
        latest = one(cur, "SELECT MAX(line_id) AS n FROM invoice_lines")["n"]
        active = {
            r["customer_id"]
            for r in all_rows(
                cur,
                "SELECT DISTINCT customer_id FROM reviews WHERE status <> 'Closed' AND archived_at IS NULL",
            )
        }
        outcomes = all_rows(
            cur,
            (
                "SELECT priority,decision,COUNT(*) AS n FROM reviews WHERE status='Closed' AND "
                "decision IS NOT NULL GROUP BY priority,decision"
            ),
        )
    ranked = ledger_ranking(latest)
    rates = {tier: sum(r["priority"] == tier for r in ranked) for tier in ("High", "Medium", "Low")}
    rows = [
        r
        for r in ranked
        if r["customer_id"] not in active and (not priority or r["priority"] == priority)
    ]
    return dict(
        total=len(rows), rates=rates, outcomes=outcomes, items=rows[(page - 1) * 25 : page * 25]
    )
