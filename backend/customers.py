"""Editable customer profiles and the read-only imported invoice ledger."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .analytics import activity, limits, series, window
from .db import all_rows, one, transaction
from .evidence import build_evidence, customer_lines, match_lines

router = APIRouter(prefix="/api")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Profile(Input):
    country: str | None = Field(default=None, max_length=100)


class Customer(Profile):
    customer_id: int = Field(gt=0, le=2_147_483_647)


def customer_or_404(cur, cid, lock=False):
    row = one(
        cur,
        "SELECT * FROM customers WHERE customer_id=%s" + (" FOR UPDATE" if lock else ""),
        (cid,),
    )
    if not row:
        raise HTTPException(404, "This customer no longer exists.")
    return row


@router.get("/customers")
def list_customers(
    q: str = "",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 8,
    sort: Literal["customer_id", "sales", "cancellations", "last_activity"] = "customer_id",
    direction: Literal["asc", "desc"] = "asc",
    start: date | None = None,
    end: date | None = None,
):
    with transaction() as cur:
        start, end = window(cur, start, end)
        term = "%" + q.strip().lstrip("#") + "%"
        where = " WHERE CAST(c.customer_id AS CHAR) LIKE %s OR c.country LIKE %s"
        count = one(cur, "SELECT COUNT(*) AS n FROM customers c" + where, (term, term))["n"]
        order_column = "c.customer_id" if sort == "customer_id" else sort
        rows = all_rows(
            cur,
            (
                "SELECT c.customer_id,c.country,c.origin,COALESCE(SUM(i.invoice_type='Sale'),0)"
                " AS sales,\n                              "
                "COALESCE(SUM(i.invoice_type='Cancellation'),0) AS "
                "cancellations,MAX(i.invoice_date) AS last_activity,"
                "\n                              (NOT EXISTS(SELECT 1 FROM invoices x WHERE "
                "x.customer_id=c.customer_id)\n                               AND NOT "
                "EXISTS(SELECT 1 FROM reviews r WHERE r.customer_id=c.customer_id)"
                "\n                               AND NOT EXISTS(SELECT 1 FROM ml_reports m "
                "WHERE m.customer_id=c.customer_id)) AS can_delete"
                "\n                              FROM customers c LEFT JOIN invoices i ON "
                "i.customer_id=c.customer_id\n                              AND "
                "i.invoice_date>=%s AND i.invoice_date<%s"
            )
            + where
            + f" GROUP BY c.customer_id ORDER BY {order_column} {direction},c.customer_id LIMIT %s OFFSET %s",
            (*limits(start, end), term, term, size, (page - 1) * size),
        )
        return {"items": rows, "total": count, "page": page, "size": size}


@router.post("/customers", status_code=201)
def create_customer(data: Customer):
    with transaction() as cur:
        cur.execute(
            "INSERT INTO customers (customer_id,country) VALUES (%s,%s)",
            (data.customer_id, data.country or None),
        )
        return customer_or_404(cur, data.customer_id)


@router.put("/customers/{cid}")
def update_customer(cid: int, data: Profile):
    with transaction() as cur:
        customer_or_404(cur, cid, True)
        cur.execute(
            (
                "UPDATE customers SET "
                "country=%s,origin=IF(origin='Analyst','Analyst','Corrected') WHERE "
                "customer_id=%s"
            ),
            (data.country or None, cid),
        )
        return customer_or_404(cur, cid)


@router.delete("/customers/{cid}")
def delete_customer(cid: int):
    with transaction() as cur:
        customer_or_404(cur, cid, True)
        protected = one(
            cur,
            """SELECT EXISTS(SELECT 1 FROM invoices WHERE customer_id=%s)
                              OR EXISTS(SELECT 1 FROM reviews WHERE customer_id=%s)
                              OR EXISTS(SELECT 1 FROM ml_reports WHERE customer_id=%s) AS in_use""",
            (cid, cid, cid),
        )
        if protected["in_use"]:
            raise HTTPException(
                409,
                "This customer has retained invoices, reports or review history. Only unused profiles can be deleted.",
            )
        cur.execute("DELETE FROM customers WHERE customer_id=%s", (cid,))
        return {"deleted": cid}


@router.get("/customers/{cid}/orders")
def get_orders(
    cid: int,
    start: date | None = None,
    end: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 10,
):
    with transaction() as cur:
        customer = customer_or_404(cur, cid)
        start, end = window(cur, start, end)
        lower, upper = limits(start, end)
        all_lines = customer_lines(cur, cid)
        pairs = match_lines(all_lines)
        lines = sorted(
            (r for r in all_lines if lower <= r["occurred_at"] < upper),
            key=lambda r: (r["occurred_at"], r["line_id"]),
            reverse=True,
        )
        shown = []
        for line in lines[(page - 1) * size : page * size]:
            pair = pairs.get(line["line_id"])
            shown.append(
                {
                    **line,
                    "line_value": line["quantity"] * line["unit_price"],
                    "possible_pair": (
                        [pair["sale"]["invoice_no"], pair["cancellation"]["invoice_no"]]
                        if pair
                        else None
                    ),
                    "minutes": pair["minutes"] if pair else None,
                }
            )
        counts = activity(cur, start, end, cid)
        if counts:
            chart = series(
                counts,
                counts[0]["day"],
                counts[-1]["day"],
                "week" if (counts[-1]["day"] - counts[0]["day"]).days <= 100 else "month",
            )
        else:
            chart = {"grain": "week", "points": []}
        requests = all_rows(
            cur,
            """SELECT review_id,status,archived_at,created_at,
                        JSON_UNQUOTE(JSON_EXTRACT(return_details,'$.refund_amount')) AS amount
                    FROM reviews WHERE customer_id=%s AND JSON_EXTRACT(return_details,'$.refund_amount') IS NOT NULL
                    ORDER BY created_at DESC,review_id DESC""",
            (cid,),
        )
        all_sales_invoices = len(
            {r["invoice_no"] for r in all_lines if r["invoice_type"] == "Sale"}
        )
        all_cancel_invoices = len(
            {r["invoice_no"] for r in all_lines if r["invoice_type"] == "Cancellation"}
        )
        all_gross_sales = sum(
            (r["quantity"] * r["unit_price"] for r in all_lines if r["quantity"] > 0), Decimal("0")
        )
        all_cancelled_val = sum(
            (-r["quantity"] * r["unit_price"] for r in all_lines if r["quantity"] < 0), Decimal("0")
        )
        all_sold_units = sum(r["quantity"] for r in all_lines if r["quantity"] > 0)
        all_returned_units = sum(-r["quantity"] for r in all_lines if r["quantity"] < 0)
        return {
            "refund_requests": requests,
            "customer": customer,
            "items": shown,
            "total": len(lines),
            "page": page,
            "size": size,
            "chart": chart,
            "net_retained": sum((r["quantity"] * r["unit_price"] for r in lines), Decimal("0")),
            "gross_sales_value": sum(
                (r["quantity"] * r["unit_price"] for r in lines if r["quantity"] > 0), Decimal("0")
            ),
            "cancelled_value": sum(
                (-r["quantity"] * r["unit_price"] for r in lines if r["quantity"] < 0), Decimal("0")
            ),
            "sold_units": sum(r["quantity"] for r in lines if r["quantity"] > 0),
            "returned_units": sum(-r["quantity"] for r in lines if r["quantity"] < 0),
            "sales": sum(r["sales"] for r in counts),
            "cancellations": sum(r["cancellations"] for r in counts),
            "all_time": {
                "sales": all_sales_invoices,
                "cancellations": all_cancel_invoices,
                "gross_sales_value": all_gross_sales,
                "cancelled_value": all_cancelled_val,
                "net_retained": all_gross_sales - all_cancelled_val,
                "sold_units": all_sold_units,
                "returned_units": all_returned_units,
            },
        }


@router.get("/customers/{cid}/evidence")
def get_evidence(cid: int, cancellation_id: int | None = None):
    with transaction() as cur:
        customer_or_404(cur, cid)
        rows = customer_lines(cur, cid)
        try:
            evidence = build_evidence(rows, cancellation_id)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {
            "evidence": evidence,
            "choices": [r for r in reversed(rows) if r["invoice_type"] == "Cancellation"],
        }
