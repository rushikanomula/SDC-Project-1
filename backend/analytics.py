"""Invoice-level dashboard counts and date buckets, queried from current stored data."""

import calendar
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, HTTPException

from .db import all_rows, one, transaction, unpack
from .model_client import CONTRACT, METRICS, VERSION

router = APIRouter(prefix="/api")


def bounds(cur):
    return one(
        cur,
        "SELECT DATE(MIN(occurred_at)) AS first_day,DATE(MAX(occurred_at)) AS last_day FROM invoice_lines",
    )


def window(cur, start=None, end=None):
    limits = bounds(cur)
    start = start or limits["first_day"] or date.today()
    end = end or limits["last_day"] or start
    if end < start or end >= date.max:
        raise HTTPException(
            422, "Choose an end date on or after the start date and before 9999-12-31."
        )
    return start, end


def limits(start, end):
    return datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)


def series(rows, start, end, requested):
    # Pick a readable scale for long ranges. Counts use each invoice's earliest line timestamp.
    grain = requested
    if (end - start).days > 365 * 12:
        grain = "year"
    elif requested == "week" and (end - start).days > 730:
        grain = "month"

    def bucket(d):
        if grain == "year":
            return date(d.year, 1, 1)
        if grain == "month":
            return d.replace(day=1)
        if grain == "week":
            return d - timedelta(days=d.weekday())
        return d

    values = defaultdict(lambda: {"sales": 0, "cancellations": 0})
    for row in rows:
        b = bucket(row["day"])
        values[b]["sales"] += int(row["sales"])
        values[b]["cancellations"] += int(row["cancellations"])
    result = []
    d = bucket(start)
    while d <= end:
        result.append({"date": d, **values[d]})
        if grain == "year":
            d = date(d.year + 1, 1, 1)
        elif grain == "month":
            d += timedelta(days=calendar.monthrange(d.year, d.month)[1])
        else:
            d += timedelta(days=7 if grain == "week" else 1)
    return {"grain": grain, "points": result}


def activity(cur, start, end, cid=None):
    clause, params = "", list(limits(start, end))
    if cid is not None:
        clause = " AND customer_id=%s"
        params.append(cid)
    return all_rows(
        cur,
        """SELECT DATE(invoice_date) AS day,SUM(invoice_type='Sale') AS sales,
                           SUM(invoice_type='Cancellation') AS cancellations FROM invoices
                           WHERE invoice_date >= %s AND invoice_date < %s"""
        + clause
        + " GROUP BY day ORDER BY day",
        params,
    )


@router.get("/meta")
def metadata():
    with transaction() as cur:
        return {
            **bounds(cur),
            "model": METRICS,
            "import_record": one(cur, "SELECT * FROM data_imports LIMIT 1"),
        }


@router.get("/overview")
def overview(start: date | None = None, end: date | None = None):
    with transaction() as cur:
        start, end = window(cur, start, end)
        totals = one(
            cur,
            """SELECT COUNT(DISTINCT customer_id) AS customers,COALESCE(SUM(invoice_type='Sale'),0) AS sales,
                            COALESCE(SUM(invoice_type='Cancellation'),0) AS cancellations
                            FROM invoices WHERE invoice_date >= %s AND invoice_date < %s""",
            limits(start, end),
        )
        totals.update(one(cur, "SELECT COUNT(DISTINCT customer_id) AS analyzed FROM ml_reports"))
        totals.update(
            one(
                cur,
                (
                    "SELECT COALESCE(SUM(status='Pending'),0) AS pending,"
                    "\n                                 COALESCE(SUM(status='Investigating'),0) "
                    "AS investigating,COALESCE(SUM(status='Closed'),0) AS closed"
                    "\n                                 FROM reviews WHERE archived_at IS NULL"
                ),
            )
        )
        totals.update(
            one(
                cur,
                (
                    "SELECT COALESCE(SUM(CASE WHEN i.invoice_type='Cancellation' THEN "
                    "-l.quantity*l.unit_price ELSE 0 END),0) AS cancelled_value,"
                    "\n                                 COALESCE(SUM(CASE WHEN "
                    "i.invoice_type='Sale' AND l.quantity>0 THEN l.quantity*l.unit_price ELSE 0"
                    " END),0) AS gross_sales_value,\n                                 "
                    "COALESCE(SUM(CASE WHEN i.invoice_type='Sale' AND l.quantity>0 THEN "
                    "l.quantity ELSE 0 END),0) AS sold_units,\n                                 "
                    "COALESCE(SUM(CASE WHEN i.invoice_type='Cancellation' AND l.quantity<0 THEN"
                    " -l.quantity ELSE 0 END),0) AS returned_units"
                    "\n                                 FROM invoice_lines l JOIN invoices i "
                    "USING(invoice_id)\n                                 WHERE i.invoice_date >="
                    " %s AND i.invoice_date < %s"
                ),
                limits(start, end),
            )
        )
        totals.update(
            one(
                cur,
                (
                    "SELECT COUNT(*) AS refund_requests_count,"
                    "\n                                 "
                    "COALESCE(SUM(CAST(JSON_UNQUOTE(JSON_EXTRACT(return_details,'$.refund_amount'))"
                    " AS DECIMAL(16,2))),0) AS refund_requests_value"
                    "\n                                 FROM reviews WHERE "
                    "JSON_EXTRACT(return_details,'$.refund_amount') IS NOT NULL"
                    "\n                                 AND "
                    "JSON_UNQUOTE(JSON_EXTRACT(return_details,'$.refund_amount')) <> ''"
                ),
            )
        )
        rows = activity(cur, start, end)
        cases = all_rows(
            cur,
            "SELECT * FROM reviews WHERE archived_at IS NULL ORDER BY priority,created_at,review_id LIMIT 8",
        )
        investigations = all_rows(
            cur,
            """SELECT review_id, customer_id, priority, status FROM reviews
            WHERE archived_at IS NULL AND status IN ('Pending','Investigating')
            ORDER BY priority, created_at, review_id LIMIT 4""",
        )
        alerts = {
            state: [
                unpack(x)
                for x in all_rows(
                    cur,
                    (
                        "SELECT * FROM reviews WHERE archived_at IS NULL AND status=%s ORDER BY"
                        " priority,created_at,review_id LIMIT 2"
                    ),
                    (state,),
                )
            ]
            for state in ("Pending", "Closed")
        }
        return {
            "totals": totals,
            "monthly": series(rows, start, end, "month"),
            "weekly": series(rows, start, end, "week"),
            "investigations": investigations,
            "cases": [unpack(x) for x in cases],
            "alerts": alerts,
        }


@router.get("/model/status")
def model_status():
    import json
    import os
    from urllib.request import Request, urlopen

    endpoint = os.getenv("FASTAPI_ML_URL", "").rstrip("/")
    if not endpoint:
        return {"mode": "Local model"}
    try:
        req = Request(
            endpoint.removesuffix("/predict") + "/health",
            headers={"ngrok-skip-browser-warning": "true"},
        )
        with urlopen(req, timeout=3) as response:
            health = json.load(response)
        if not isinstance(health, dict) or (
            health.get("contract"),
            health.get("model_version"),
        ) != (CONTRACT, VERSION):
            return {"mode": "Hosted model version incompatible"}
        return {"mode": "Hosted model reachable"}
    except (OSError, ValueError):
        return {
            "mode": (
                "Hosted model unreachable · local fallback enabled"
                if os.getenv("MODEL_FALLBACK", "local") == "local"
                else "Hosted model unreachable"
            )
        }
