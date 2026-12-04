"""Review priority comes from evidence. Status and decision come from a human analyst."""

import json
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, field_validator

from .customers import Input, customer_or_404
from .db import all_rows, one, pack, transaction, unpack
from .evidence import build_evidence, customer_lines

router = APIRouter(prefix="/api")
Status = Literal["Pending", "Investigating", "Closed"]
Priority = Literal["High", "Medium", "Low"]
Decision = Literal["Needs follow-up", "No action", "Escalate"]
Disposition = Literal["Benign mistake", "Product issue", "Abuse escalated"]
SLA = "open_seconds + COALESCE(GREATEST(0,TIMESTAMPDIFF(SECOND,open_since,UTC_TIMESTAMP(6))),0)"


class Reviewer(Input):
    reviewer_name: str | None = Field(default=None, max_length=80)
    reviewer_role: Literal["Analyst", "Review lead", "Store operations"] | None = None

    @field_validator("reviewer_name", mode="before")
    @classmethod
    def clean_reviewer_name(cls, value):
        """Accept optional self-reported names; trim before enforcing the length limit."""
        if isinstance(value, str):
            value = value.strip()
            if len(value) > 80:
                raise ValueError("Reviewer name must be at most 80 characters.")
            return value or None
        return value


class NewReview(Reviewer):
    from_triage: bool = False
    customer_id: int = Field(gt=0)
    cancellation_id: int | None = Field(default=None, gt=0)
    note: str = Field(default="", max_length=5000)
    order_id: str | None = Field(default=None, max_length=32)
    product: str | None = Field(default=None, max_length=255)
    purchase_date: date | None = None
    return_date: date | None = None
    refund_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    return_reason: str | None = Field(default=None, max_length=500)
    product_condition: str | None = Field(default=None, max_length=100)
    shipping_information: str | None = Field(default=None, max_length=500)


class Version(Reviewer):
    expected_update: str = Field(min_length=1, max_length=40)


class ReviewEdit(Version):
    status: Status
    decision: Decision | None = None
    note: str = Field(default="", max_length=5000)
    disposition: Disposition | None = None


class Note(Reviewer):
    note: str = Field(min_length=1, max_length=5000)


def reviewer_values(data, previous=None):
    """Snapshot self-reported labels; omitted fields retain the review's current labels."""
    previous = previous or {}
    return tuple(
        getattr(data, field) if field in data.model_fields_set else previous.get(field)
        for field in ("reviewer_name", "reviewer_role")
    )


def save_reviewer(cur, rid, values):
    cur.execute(
        "UPDATE reviews SET reviewer_name=%s,reviewer_role=%s WHERE review_id=%s",
        (*values, rid),
    )


def review_or_404(cur, rid, lock=False):
    row = one(
        cur,
        f"SELECT reviews.*,({SLA}) AS sla_seconds FROM reviews WHERE review_id=%s"
        + (" FOR UPDATE" if lock else ""),
        (rid,),
    )
    if not row:
        raise HTTPException(404, "This review no longer exists.")
    return unpack(row)


def editable(cur, rid):
    row = review_or_404(cur, rid, True)
    if row["archived_at"] is not None:
        raise HTTPException(
            409, "This case is archived. Its evidence and decision history are read-only."
        )
    return row


def check_version(row, expected):
    if expected != row["updated_at"].isoformat():
        raise HTTPException(
            409,
            "This case changed in another view. Reopen it to see the latest history before saving.",
        )


def latest_segment(cur, cid):
    return one(
        cur,
        """SELECT report_id,cluster_label,saved_at,method,model_version FROM ml_reports
                     WHERE customer_id=%s ORDER BY saved_at DESC,report_id DESC LIMIT 1""",
        (cid,),
    )


def detail(cur, rid):
    """Assemble a stored review with its ledger summary and immutable event history."""
    row = review_or_404(cur, rid)
    frozen = row.pop("archived_model")
    raw_details = row.get("return_details")
    row["return_details"] = (
        json.loads(raw_details) if isinstance(raw_details, (str, bytes)) else raw_details
    )
    row["latest_report"] = (
        (json.loads(frozen) if frozen else None)
        if row["archived_at"]
        else latest_segment(cur, row["customer_id"])
    )
    lines = customer_lines(cur, row["customer_id"])
    sales_lines = [line for line in lines if line["invoice_type"] == "Sale"]
    return_lines = [line for line in lines if line["invoice_type"] == "Cancellation"]
    gross_sales = float(
        sum(line["quantity"] * line["unit_price"] for line in sales_lines if line["quantity"] > 0)
    )
    returned_val = float(
        sum(-line["quantity"] * line["unit_price"] for line in return_lines if line["quantity"] < 0)
    )
    row["ledger_summary"] = {
        "sales_invoices": len({line["invoice_no"] for line in sales_lines}),
        "return_invoices": len({line["invoice_no"] for line in return_lines}),
        "gross_sales_value": gross_sales,
        "returned_value": returned_val,
        "net_retained": gross_sales - returned_val,
        "sold_units": int(sum(line["quantity"] for line in sales_lines if line["quantity"] > 0)),
        "returned_units": int(
            sum(-line["quantity"] for line in return_lines if line["quantity"] < 0)
        ),
    }
    row["history"] = all_rows(
        cur,
        (
            "SELECT e.*,u.username AS actor FROM review_events e LEFT JOIN workspace_users u ON"
            " u.user_id=e.analyst_id WHERE review_id=%s ORDER BY recorded_at DESC,event_id DESC"
        ),
        (rid,),
    )
    changes = all_rows(
        cur,
        """SELECT n.* FROM review_note_revisions n JOIN review_events e USING(event_id)
                            WHERE e.review_id=%s ORDER BY n.revision_id""",
        (rid,),
    )
    by_event = {}
    for change in changes:
        by_event.setdefault(change["event_id"], []).append(change)
    for event in row["history"]:
        edits = by_event.get(event["event_id"], [])
        event["revisions"] = edits
        event["current_note"] = edits[-1]["note"] if edits else event["note"]
    return row


def review_filters(q, status, priority, scope):
    """Use the same parameterized filters for the screen and CSV export."""
    scope_filter = "archived_at IS NOT NULL" if scope == "archived" else "archived_at IS NULL"
    tests, params = [scope_filter], []
    if status:
        tests.append("status=%s")
        params.append(status)
    if priority:
        tests.append("priority=%s")
        params.append(priority)
    if q.strip():
        like = "%" + q.strip().lstrip("#") + "%"
        tests.append(
            (
                "(CAST(customer_id AS CHAR) LIKE %s OR "
                "CONCAT('RD-',IF(review_id<1000,LPAD(review_id,3,'0'),review_id)) LIKE %s"
                "\n                         OR reason LIKE %s OR "
                "evidence->>'$.sale.invoice_no' LIKE %s OR "
                "evidence->>'$.cancellation.invoice_no' LIKE %s)"
            )
        )
        params.extend([like] * 5)
    where = " WHERE " + " AND ".join(tests) if tests else ""
    return scope_filter, where, params


@router.get("/reviews")
def list_reviews(
    q: str = "",
    status: Status | None = None,
    priority: Priority | None = None,
    scope: Literal["active", "archived"] = "active",
    sort: Literal["priority", "oldest", "newest"] = "priority",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 12,
):
    with transaction() as cur:
        scope_filter, where, params = review_filters(q, status, priority, scope)
        total = one(cur, "SELECT COUNT(*) AS n FROM reviews" + where, params)["n"]
        ordering = {
            "oldest": "sla_seconds DESC",
            "newest": "sla_seconds ASC",
            "priority": "priority,sla_seconds DESC",
        }[sort]
        rows = all_rows(
            cur,
            f"SELECT reviews.*,({SLA}) AS sla_seconds FROM reviews"
            + where
            + f" ORDER BY {ordering},review_id LIMIT %s OFFSET %s",
            (*params, size, (page - 1) * size),
        )
        counters = {
            r["status"]: r["n"]
            for r in all_rows(
                cur,
                "SELECT status,COUNT(*) AS n FROM reviews WHERE "
                + scope_filter
                + " GROUP BY status",
            )
        }
        return {
            "items": [unpack(r) for r in rows],
            "total": total,
            "counters": counters,
            "page": page,
            "size": size,
        }


def csv_cell(value):
    """Keep text as text when a reviewer opens the CSV in a spreadsheet."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.get("/reviews/export.csv")
def export_reviews(
    q: str = "",
    status: Status | None = None,
    priority: Priority | None = None,
    scope: Literal["active", "archived"] = "active",
    sort: Literal["priority", "oldest", "newest"] = "priority",
):
    import csv
    import io

    from fastapi.responses import StreamingResponse

    _, where, params = review_filters(q, status, priority, scope)
    columns = (
        "review_id",
        "customer_id",
        "priority",
        "status",
        "decision",
        "disposition",
        "reviewer_name",
        "reviewer_role",
        "reason",
        "created_at",
        "updated_at",
        "sla_seconds",
    )
    ordering = {
        "oldest": "sla_seconds DESC",
        "newest": "sla_seconds ASC",
        "priority": "priority,sla_seconds DESC",
    }[sort]
    with transaction() as cur:
        rows = all_rows(
            cur,
            f"SELECT {','.join(columns[:-1])},({SLA}) AS sla_seconds FROM reviews"
            + where
            + f" ORDER BY {ordering},review_id",
            params,
        )

    def content():
        # UTF-8 BOM gives Excel the correct encoding; RFC CSV quoting preserves notes and commas.
        yield "\ufeff"
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(columns)
        yield buffer.getvalue()
        for row in rows:
            buffer.seek(0)
            buffer.truncate(0)
            writer.writerow([csv_cell(row.get(key)) for key in columns])
            yield buffer.getvalue()

    return StreamingResponse(
        content(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="reversal-desk-reviews.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/reviews/{rid}")
def get_review(rid: int):
    with transaction() as cur:
        return detail(cur, rid)


@router.post("/reviews", status_code=201)
def create_review(data: NewReview):
    """Open one review using customer evidence and save its first audit event."""
    with transaction() as cur:
        customer_or_404(cur, data.customer_id, True)
        if data.from_triage:
            existing = one(
                cur,
                (
                    "SELECT review_id FROM reviews WHERE customer_id=%s AND archived_at IS NULL"
                    " AND status <> 'Closed' ORDER BY review_id LIMIT 1 FOR UPDATE"
                ),
                (data.customer_id,),
            )
            if existing:
                return detail(cur, existing["review_id"])
        try:
            ev = build_evidence(customer_lines(cur, data.customer_id), data.cancellation_id)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if data.purchase_date and data.return_date and data.return_date < data.purchase_date:
            raise HTTPException(422, "Return date must be on or after purchase date.")
        details = data.model_dump(
            include={
                "order_id",
                "product",
                "purchase_date",
                "return_date",
                "refund_amount",
                "return_reason",
                "product_condition",
                "shipping_information",
            },
            exclude_none=True,
        )
        cur.execute(
            """INSERT INTO reviews
            (customer_id,priority,reason,evidence,return_details,reviewer_name,reviewer_role)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (
                data.customer_id,
                ev["priority"],
                ev["reason"],
                pack(ev),
                pack(details) if details else None,
                *reviewer_values(data),
            ),
        )
        rid = cur.lastrowid
        cur.execute(
            """INSERT INTO review_events
            (review_id,event_type,status,note,reviewer_name,reviewer_role)
            VALUES (%s,'Opened','Pending',%s,%s,%s)""",
            (rid, data.note or None, *reviewer_values(data)),
        )
        return detail(cur, rid)


@router.put("/reviews/{rid}")
def update_review(rid: int, data: ReviewEdit):
    with transaction() as cur:
        row = editable(cur, rid)
        check_version(row, data.expected_update)
        if data.status == "Closed" and not data.disposition:
            raise HTTPException(422, "Choose a closure disposition before closing the case.")
        if data.status != "Closed" and data.disposition:
            raise HTTPException(422, "A closure disposition applies to a closed case.")
        if (
            (data.status, data.decision, data.disposition)
            == (
                row["status"],
                row["decision"],
                row["disposition"],
            )
            and not data.note
            and reviewer_values(data, row) == (row.get("reviewer_name"), row.get("reviewer_role"))
        ):
            return detail(cur, rid)
        labels = reviewer_values(data, row)
        save_reviewer(cur, rid, labels)
        now = one(cur, "SELECT UTC_TIMESTAMP(6) AS at")["at"]
        since, closed, seconds = row["open_since"], row["closed_at"], row["open_seconds"]
        if data.status == "Closed" and since is not None:
            seconds += max(0, int((now - since).total_seconds()))
            since, closed = None, now
        elif data.status != "Closed" and since is None:
            since, closed = now, None
        cur.execute(
            """UPDATE reviews SET status=%s,decision=%s,disposition=%s,open_since=%s,closed_at=%s,
                       open_seconds=%s,updated_at=%s WHERE review_id=%s""",
            (data.status, data.decision, data.disposition, since, closed, seconds, now, rid),
        )
        cur.execute(
            """INSERT INTO review_events
            (review_id,event_type,status,decision,disposition,note,reviewer_name,reviewer_role)
            VALUES (%s,'Updated',%s,%s,%s,%s,%s,%s)""",
            (rid, data.status, data.decision, data.disposition, data.note or None, *labels),
        )
        return detail(cur, rid)


@router.post("/reviews/{rid}/notes", status_code=201)
def add_note(rid: int, data: Note):
    with transaction() as cur:
        row = editable(cur, rid)
        labels = reviewer_values(data, row)
        save_reviewer(cur, rid, labels)
        cur.execute(
            """INSERT INTO review_events
            (review_id,event_type,status,decision,disposition,note,reviewer_name,reviewer_role)
            VALUES (%s,'Note added',%s,%s,%s,%s,%s,%s)""",
            (rid, row["status"], row["decision"], row["disposition"], data.note, *labels),
        )
        cur.execute("UPDATE reviews SET updated_at=UTC_TIMESTAMP(6) WHERE review_id=%s", (rid,))
        return detail(cur, rid)


@router.post("/reviews/{rid}/archive")
def archive_review(rid: int, data: Version):
    with transaction() as cur:
        row = review_or_404(cur, rid, True)
        if row["archived_at"] is not None:
            return detail(cur, rid)
        check_version(row, data.expected_update)
        if row["status"] != "Closed" or not row["disposition"]:
            raise HTTPException(409, "Close the case with a disposition before archiving it.")
        labels = reviewer_values(data, row)
        save_reviewer(cur, rid, labels)
        snapshot = latest_segment(cur, row["customer_id"])
        cur.execute(
            (
                "UPDATE reviews SET "
                "archived_at=UTC_TIMESTAMP(6),updated_at=UTC_TIMESTAMP(6),archived_model=%s "
                "WHERE review_id=%s"
            ),
            (pack(snapshot) if snapshot else None, rid),
        )
        cur.execute(
            """INSERT INTO review_events
            (review_id,event_type,status,decision,disposition,reviewer_name,reviewer_role)
            VALUES (%s,'Archived','Closed',%s,%s,%s,%s)""",
            (rid, row["decision"], row["disposition"], *labels),
        )
        return detail(cur, rid)


def revise_note(rid, eid, text, expected_revision):
    """Append a note revision only when the caller has the current revision."""
    with transaction() as cur:
        editable(cur, rid)
        event = one(
            cur,
            "SELECT event_id,note FROM review_events WHERE review_id=%s AND event_id=%s",
            (rid, eid),
        )
        if not event or not event["note"]:
            raise HTTPException(404, "This note does not exist on this case.")
        last = one(
            cur,
            (
                "SELECT revision_id,change_type FROM review_note_revisions WHERE event_id=%s "
                "ORDER BY revision_id DESC LIMIT 1"
            ),
            (eid,),
        )
        if last and last["change_type"] == "Removed":
            raise HTTPException(404, "This note has already been removed.")
        if (last["revision_id"] if last else 0) != expected_revision:
            raise HTTPException(
                409, "This note changed in another view. Reopen the case before editing."
            )
        cur.execute(
            "INSERT INTO review_note_revisions (event_id,change_type,note) VALUES (%s,%s,%s)",
            (eid, "Edited" if text else "Removed", text),
        )
        cur.execute("UPDATE reviews SET updated_at=UTC_TIMESTAMP(6) WHERE review_id=%s", (rid,))
        return detail(cur, rid)


@router.put("/reviews/{rid}/notes/{eid}")
def edit_note(rid: int, eid: int, data: Note, expected_revision: int = 0):
    return revise_note(rid, eid, data.note, expected_revision)


@router.delete("/reviews/{rid}/notes/{eid}")
def delete_note(rid: int, eid: int, expected_revision: int = 0):
    return revise_note(rid, eid, None, expected_revision)
