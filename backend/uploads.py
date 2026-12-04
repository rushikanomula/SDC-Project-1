"""Append complete, previously unseen invoices from an Online Retail CSV."""

import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from itertools import islice
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile

from .db import one, transaction

router = APIRouter(prefix="/api")
COLUMNS = (
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
)
MAX_BYTES = 64 * 1024 * 1024


@lru_cache(maxsize=8192)
def invoice_date(text, slash_format=None):
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%d-%m-%Y %H:%M",
        *([slash_format] if slash_format else []),
    ):
        try:
            value = datetime.strptime(text.replace("T", " "), fmt)
        except ValueError:
            continue
        if 1000 <= value.year < 9999:
            return value
    raise ValueError("InvoiceDate must be an ISO date/time or a day-first date and time.")


def integer(text, low, high, field):
    value = Decimal(text)
    if not value.is_finite() or not low <= value <= high or value != value.to_integral_value():
        raise ValueError(f"{field} must be a whole number between {low} and {high}.")
    return int(value)


def read_rows(source, counts):
    """Validate identified CSV rows and count skipped anonymous rows before import."""
    rows = csv.DictReader(source, strict=True)
    headers = rows.fieldnames or []
    if len(set(headers)) != len(headers) or not set(COLUMNS).issubset(headers):
        raise ValueError("Include each required column once: " + ", ".join(COLUMNS))
    orders = set()
    for record in rows:
        stamp = (record.get("InvoiceDate") or "").strip()
        if "/" in stamp:
            parts = stamp.split()[0].split("/")
            if len(parts) != 3:
                raise ValueError("Use ISO invoice dates.")
            first, second = map(int, parts[:2])
            orders.add("slash")
            if first > 12:
                orders.add("day")
            if second > 12:
                orders.add("month")
    if "slash" in orders and len(orders) != 2:
        raise ValueError("Ambiguous or mixed slash dates. Use YYYY-MM-DD HH:MM.")
    fmt = "%m/%d/%Y %H:%M" if "month" in orders else "%d/%m/%Y %H:%M"
    source.seek(0)
    rows = csv.DictReader(source, strict=True)
    for row in rows:
        try:
            counts["rows"] += 1
            if None in row or any(row[k] is None for k in COLUMNS):
                raise ValueError("The number of fields differs from the header.")
            invoice, stock, name, quantity, at, price, cid, country = (
                row[k].strip() for k in COLUMNS
            )
            if not cid:
                counts["anonymous"] += 1
                continue
            if (
                not invoice
                or not stock
                or any(
                    len(v) > limit
                    for v, limit in ((invoice, 32), (stock, 30), (name, 255), (country, 100))
                )
            ):
                raise ValueError("InvoiceNo and StockCode are required. Check text field lengths.")
            customer = integer(cid, 1, 2_147_483_647, "CustomerID")
            qty = integer(quantity, -2_147_483_648, 2_147_483_647, "Quantity")
            price = Decimal(price)
            if (
                not qty
                or not price.is_finite()
                or not 0 <= price < 10**12
                or price != price.quantize(Decimal("0.0001"))
            ):
                raise ValueError(
                    "Quantity must be nonzero and UnitPrice must be nonnegative with up to four decimal places."
                )
            yield (
                customer,
                invoice,
                stock,
                name,
                qty,
                invoice_date(at, fmt),
                price,
                country or None,
            )
        except (InvalidOperation, ValueError) as exc:
            detail = "Invalid numeric value." if isinstance(exc, InvalidOperation) else str(exc)
            raise ValueError(f"CSV line {rows.line_num}: {detail}") from exc


@router.post("/imports", status_code=201)
def import_csv(file: UploadFile):
    if file.size is None or file.size > MAX_BYTES:
        raise HTTPException(413, "Choose a CSV of at most 64 MiB.")
    counts = {"rows": 0, "anonymous": 0}
    try:
        with (
            transaction() as cur,
            io.TextIOWrapper(file.file, encoding="utf-8-sig", newline="") as source,
        ):
            cur.execute("""CREATE TEMPORARY TABLE incoming_lines (
                row_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY, customer_id INT UNSIGNED, invoice_no VARCHAR(32),
                stock_code VARCHAR(30), product_name VARCHAR(255), quantity INT, occurred_at DATETIME,
                unit_price DECIMAL(16,4), country VARCHAR(100), INDEX(customer_id,invoice_no)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            rows = read_rows(source, counts)
            while batch := list(islice(rows, 1000)):
                cur.executemany(
                    """INSERT INTO incoming_lines(customer_id,invoice_no,stock_code,product_name,
                    quantity,occurred_at,unit_price,country) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    batch,
                )
            if counts["rows"] == counts["anonymous"]:
                raise ValueError("The CSV contains no identified customer lines.")
            # Serialize overlap detection and append. Closing the connection releases this lock after commit.
            if (
                one(cur, "SELECT GET_LOCK(CONCAT('rd.',LEFT(SHA2(DATABASE(),256),48)),20) AS held")[
                    "held"
                ]
                != 1
            ):
                raise HTTPException(409, "Another upload is committing. Retry this file.")
            cur.execute("""DELETE t FROM incoming_lines t JOIN invoices i
                ON i.customer_id=t.customer_id AND i.invoice_no=t.invoice_no""")
            counts["existing_lines"] = cur.rowcount
            cur.execute(
                (
                    "INSERT INTO customers(customer_id,country,origin)\n                SELECT "
                    "ranked.customer_id,ranked.country,'Dataset' FROM (\n                  SELECT "
                    "customer_id,country,ROW_NUMBER() OVER(PARTITION BY customer_id ORDER BY "
                    "occurred_at DESC,row_id DESC) AS rn\n                  FROM incoming_lines) "
                    "ranked LEFT JOIN customers c USING(customer_id)\n                WHERE "
                    "ranked.rn=1 AND c.customer_id IS NULL"
                )
            )
            counts["new_customers"] = cur.rowcount
            cur.execute("SET @desk_importing=1")
            cur.execute("""INSERT INTO invoices(customer_id,invoice_no,invoice_type,invoice_date)
                SELECT customer_id,invoice_no,IF(LEFT(BINARY invoice_no,1)='C','Cancellation','Sale'),MIN(occurred_at)
                FROM incoming_lines GROUP BY customer_id,invoice_no""")
            counts["new_invoices"] = cur.rowcount
            cur.execute(
                (
                    "INSERT INTO "
                    "invoice_lines(invoice_id,stock_code,product_name,quantity,unit_price,occurred_at,origin)"
                    "\n                SELECT "
                    "i.invoice_id,t.stock_code,t.product_name,t.quantity,t.unit_price,t.occurred_at,'Dataset'"
                    "\n                FROM incoming_lines t JOIN invoices i ON "
                    "i.customer_id=t.customer_id AND i.invoice_no=t.invoice_no ORDER BY "
                    "t.row_id"
                )
            )
            counts["new_lines"] = cur.rowcount
            cur.execute("SET @desk_importing=NULL")
            cur.execute(
                """INSERT INTO csv_uploads(filename,source_rows,added_lines,added_invoices,
                added_customers,skipped_existing,skipped_anonymous) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (
                    Path(file.filename or "upload.csv").name[:255],
                    counts["rows"],
                    counts["new_lines"],
                    counts["new_invoices"],
                    counts["new_customers"],
                    counts["existing_lines"],
                    counts["anonymous"],
                ),
            )
    except (ValueError, UnicodeError, csv.Error) as exc:
        raise HTTPException(422, str(exc)) from exc
    return counts
