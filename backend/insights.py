"""Cancellation hotspots for the Insights page: products, countries and timing.

Every figure is an aggregate over the stored invoice ledger for the selected date range.
"""

from datetime import date
from functools import lru_cache

from fastapi import APIRouter

from .analytics import limits, window
from .db import all_rows, one, transaction

router = APIRouter(prefix="/api")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


@router.get("/insights")
def insights(start: date | None = None, end: date | None = None):
    with transaction() as cur:
        start, end = window(cur, start, end)
        span = limits(start, end)

        # Products: cancelled units/value against units sold in the same range.
        products = all_rows(
            cur,
            (
                "\n            SELECT l.stock_code,\n                   MAX(l.product_name) AS "
                "product_name,\n                   SUM(CASE WHEN i.invoice_type='Cancellation' "
                "THEN -l.quantity ELSE 0 END) AS cancelled_units,\n                   SUM(CASE "
                "WHEN i.invoice_type='Sale' AND l.quantity > 0 THEN l.quantity ELSE 0 END) AS "
                "sold_units,\n                   SUM(CASE WHEN i.invoice_type='Cancellation' "
                "THEN -l.quantity*l.unit_price ELSE 0 END) AS cancelled_value,"
                "\n                   SUM(CASE WHEN i.invoice_type='Sale' AND l.quantity > 0 "
                "THEN l.quantity*l.unit_price ELSE 0 END) AS sales_value,\n                   "
                "COUNT(DISTINCT CASE WHEN i.invoice_type='Cancellation' THEN i.customer_id END)"
                " AS customers\n            FROM invoice_lines l JOIN invoices i "
                "USING(invoice_id)\n            WHERE i.invoice_date >= %s AND i.invoice_date < "
                "%s\n            GROUP BY l.stock_code\n            HAVING cancelled_value > 0"
                "\n            ORDER BY cancelled_value DESC LIMIT 10"
            ),
            span,
        )

        # Countries: share of each country's invoices that are cancellations.
        countries = all_rows(
            cur,
            """
            SELECT COALESCE(c.country,'Unknown') AS country,
                   COUNT(*) AS invoices,
                   SUM(i.invoice_type='Sale') AS sales,
                   SUM(i.invoice_type='Cancellation') AS cancellations,
                   COUNT(DISTINCT i.customer_id) AS customers
            FROM invoices i JOIN customers c USING(customer_id)
            WHERE i.invoice_date >= %s AND i.invoice_date < %s
            GROUP BY country HAVING invoices >= 50
            ORDER BY SUM(i.invoice_type='Cancellation')/COUNT(*) DESC LIMIT 8""",
            span,
        )

        # Timing: cancellation invoices by weekday and hour.
        cells = all_rows(
            cur,
            """
            SELECT WEEKDAY(invoice_date) AS day, HOUR(invoice_date) AS hour, COUNT(*) AS n
            FROM invoices WHERE invoice_type='Cancellation' AND invoice_date >= %s AND invoice_date < %s
            GROUP BY day, hour""",
            span,
        )

        totals = one(
            cur,
            """
            SELECT COALESCE(SUM(invoice_type='Sale'),0) AS sales,
                   COALESCE(SUM(invoice_type='Cancellation'),0) AS cancellations,
                   COUNT(DISTINCT CASE WHEN invoice_type='Cancellation' THEN customer_id END) AS customers
            FROM invoices WHERE invoice_date >= %s AND invoice_date < %s""",
            span,
        )
        totals.update(
            one(
                cur,
                (
                    "\n            SELECT COUNT(DISTINCT CASE WHEN i.invoice_type='Cancellation'"
                    " THEN l.stock_code END) AS products,\n                   COALESCE(SUM(CASE "
                    "WHEN i.invoice_type='Cancellation' THEN -l.quantity*l.unit_price ELSE 0 "
                    "END),0) AS cancelled_value,\n                   COALESCE(SUM(CASE WHEN "
                    "i.invoice_type='Sale' AND l.quantity > 0 THEN l.quantity*l.unit_price ELSE"
                    " 0 END),0) AS gross_sales_value,\n                   COALESCE(SUM(CASE WHEN"
                    " i.invoice_type='Sale' AND l.quantity > 0 THEN l.quantity ELSE 0 END),0) "
                    "AS sold_units,\n                   COALESCE(SUM(CASE WHEN "
                    "i.invoice_type='Cancellation' THEN -l.quantity ELSE 0 END),0) AS "
                    "returned_units\n            FROM invoice_lines l JOIN invoices i "
                    "USING(invoice_id)\n            WHERE i.invoice_date >= %s AND "
                    "i.invoice_date < %s"
                ),
                span,
            )
        )

    hours = sorted({int(c["hour"]) for c in cells}) or list(range(8, 19))
    hours = list(range(min(hours), max(hours) + 1))
    grid = {(int(c["day"]), int(c["hour"])): int(c["n"]) for c in cells}
    peak = max(cells, key=lambda c: c["n"], default=None)
    top_share = (
        (float(products[0]["cancelled_value"]) / float(totals["cancelled_value"]))
        if products and float(totals["cancelled_value"])
        else 0
    )
    return {
        "range": {"start": start, "end": end},
        "totals": totals,
        "top_share": top_share,
        "products": [
            {
                **p,
                "cancelled_units": int(p["cancelled_units"]),
                "sold_units": int(p["sold_units"]),
                "cancelled_value": float(p["cancelled_value"]),
                "sales_value": float(p["sales_value"]),
                "customers": int(p["customers"]),
            }
            for p in products
        ],
        "countries": [
            {
                **c,
                "invoices": int(c["invoices"]),
                "sales": int(c["sales"]),
                "cancellations": int(c["cancellations"]),
                "customers": int(c["customers"]),
            }
            for c in countries
        ],
        "heatmap": {
            "days": DAYS,
            "hours": hours,
            "rows": [[grid.get((d, h), 0) for h in hours] for d in range(7)],
        },
        "peak": (
            {"day": DAYS[int(peak["day"])], "hour": int(peak["hour"]), "n": int(peak["n"])}
            if peak
            else None
        ),
    }


@router.get("/attention")
def attention():
    """Top uncovered High-priority customers for the Overview 'Needs attention' panel."""
    from .behaviour import triage

    data = triage(priority="High", page=1)
    return {"total": data["total"], "items": data["items"][:5]}


def sensitivity_counts(rows, start, end, windows=(15, 30, 60, 120)):
    """Count one-use matches by cancellation timestamp; each customer remains isolated."""
    from collections import defaultdict
    from datetime import timedelta

    from .evidence import match_lines

    histories = defaultdict(list)
    for row in rows:
        histories[row["customer_id"]].append(row)
    result = []
    for minutes in windows:
        pairs = customers = 0
        for history in histories.values():
            found = match_lines(history, window=timedelta(minutes=minutes))
            count = sum(
                key == pair["cancellation"]["line_id"]
                and start <= pair["cancellation"]["occurred_at"] < end
                for key, pair in found.items()
            )
            pairs += count
            customers += count > 0
        result.append({"minutes": minutes, "pairs": pairs, "customers": customers})
    return result


def review_timing(rows):
    """Median accumulated open hours by priority/disposition for currently closed reviews."""
    from collections import defaultdict
    from statistics import median

    groups = defaultdict(list)
    for row in rows:
        groups[(row["priority"], row["disposition"])].append(int(row["open_seconds"]))
    tiers = {"High": 0, "Medium": 1, "Low": 2}
    return [
        {
            "priority": priority,
            "disposition": disposition,
            "count": len(seconds),
            "median_hours": round(median(seconds) / 3600, 2),
        }
        for (priority, disposition), seconds in sorted(
            groups.items(), key=lambda item: (tiers[item[0][0]], item[0][1] or "")
        )
    ]


@router.get("/insights/review-timing")
def review_timing_summary():
    with transaction() as cur:
        rows = all_rows(
            cur,
            """SELECT priority,disposition,open_seconds FROM reviews
            WHERE status='Closed' AND closed_at IS NOT NULL""",
        )
    return {"items": review_timing(rows), "scope": "All review dates; currently closed reviews"}


# The ledger is append-only: new rows invalidate the small, per-database LRU cache.


@lru_cache(maxsize=8)
def cached_sensitivity(namespace, start, end, max_line):
    from datetime import datetime, timedelta

    from .evidence import LINES

    earliest = max(datetime.min + timedelta(days=1), start) - timedelta(days=1)
    with transaction() as cur:
        rows = all_rows(
            cur, LINES + " WHERE l.occurred_at >= %s AND l.occurred_at < %s", (earliest, end)
        )
    return sensitivity_counts(rows, start, end)


@router.get("/insights/rule-sensitivity")
def rule_sensitivity(start: date | None = None, end: date | None = None):
    from .db import settings

    with transaction() as cur:
        start, end = window(cur, start, end)
        max_line = one(cur, "SELECT MAX(line_id) AS n FROM invoice_lines")["n"]
    config = settings()
    namespace = (config["host"], config["port"], config["database"])
    return {
        "items": cached_sensitivity(namespace, *limits(start, end), max_line),
        "default_minutes": 60,
        "scope": "Cancellations inside the selected range; earlier sales may support a match",
    }
