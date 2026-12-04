"""Invoice evidence is independent of the model. The same policy powers cases and reports."""

from collections import defaultdict, deque
from datetime import timedelta

from .db import all_rows

LINES = """SELECT l.line_id,i.customer_id,i.invoice_no,i.invoice_type,l.stock_code,l.product_name,
                  l.quantity,l.unit_price,l.occurred_at,l.origin
             FROM invoices i JOIN invoice_lines l ON l.invoice_id=i.invoice_id"""


def customer_lines(cur, customer_id):
    return all_rows(
        cur, LINES + " WHERE i.customer_id=%s ORDER BY l.occurred_at,l.line_id", (customer_id,)
    )


def match_lines(lines, window=timedelta(hours=1)):
    """One sale line can support at most one suggested match. Prefer the closest earlier sale."""
    if window < timedelta(0):
        raise ValueError("The matching window must be nonnegative.")
    sales, pairs = defaultdict(deque), {}
    ordered = sorted(
        lines, key=lambda r: (r["occurred_at"], r["invoice_type"] != "Sale", r["line_id"])
    )
    for row in ordered:
        key = (row.get("customer_id"), row["stock_code"].casefold(), abs(row["quantity"]))
        candidates = sales[key]
        if row["invoice_type"] == "Sale":
            candidates.append(row)
            continue
        while candidates and row["occurred_at"] - candidates[0]["occurred_at"] > window:
            candidates.popleft()
        if candidates:
            sale = candidates.pop()
            pair = {
                "sale": sale,
                "cancellation": row,
                "minutes": int((row["occurred_at"] - sale["occurred_at"]).total_seconds() // 60),
            }
            pairs[row["line_id"]] = pairs[sale["line_id"]] = pair
    return pairs


def build_evidence(lines, cancellation_id=None):
    """Rank a customer’s lines; a selected cancellation must belong to that history."""
    pairs = match_lines(lines)
    cancellations = sorted(
        (r for r in lines if r["invoice_type"] == "Cancellation"),
        key=lambda r: (r["occurred_at"], r["line_id"]),
        reverse=True,
    )
    if cancellation_id is not None:
        chosen = next((r for r in cancellations if r["line_id"] == cancellation_id), None)
        if chosen is None:
            raise ValueError("That cancellation line does not belong to this customer.")
    else:
        chosen = next((r for r in cancellations if r["line_id"] in pairs), None)
        chosen = chosen or next(iter(cancellations), None)
    if chosen and chosen["line_id"] in pairs:
        pair = pairs[chosen["line_id"]]
        return {
            **pair,
            "priority": "High",
            "rule": "Same customer, stock code and absolute quantity within 60 minutes.",
            "reason": f"{pair['sale']['invoice_no']} and {chosen['invoice_no']} are {pair['minutes']} min apart.",
        }
    if chosen:
        end = chosen["occurred_at"]
        count = len(
            {
                r["invoice_no"]
                for r in cancellations
                if end - timedelta(days=30) < r["occurred_at"] <= end
            }
        )
        if count >= 2:
            return {
                "sale": None,
                "cancellation": chosen,
                "minutes": None,
                "priority": "Medium",
                "rule": "At least two distinct cancellation invoices in the preceding 30 days.",
                "reason": f"{count} cancellation invoices in 30 days, including {chosen['invoice_no']}.",
            }
        return {
            "sale": None,
            "cancellation": chosen,
            "minutes": None,
            "priority": "Low",
            "rule": "Single cancellation in 30 days without a matching sale inside 60 minutes.",
            "reason": f"Cancellation {chosen['invoice_no']} has no rapid matching sale.",
        }
    sale = max(lines, key=lambda r: (r["occurred_at"], r["line_id"]), default=None)
    return {
        "sale": sale,
        "cancellation": None,
        "minutes": None,
        "priority": "Low",
        "rule": "Manual review without cancellation evidence.",
        "reason": "No cancellation invoices in the saved history.",
    }
