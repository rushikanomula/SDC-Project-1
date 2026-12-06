"""Import the supplied CSV once, including repeated source rows retained by training."""

import csv
import gzip
from datetime import datetime
from functools import lru_cache
from itertools import groupby, islice

from model.behaviour import FEATURES
from model.inference import MODEL_DIR

from .behaviour import explain
from .db import ROOT, connect, pack
from .evidence import LINES, build_evidence
from .migrations import seal_evidence, upgrade
from .model_client import VERSION

DATA = ROOT / "data"
IMPORT_NAME = "Online Retail / supplied training export"


@lru_cache(maxsize=None)
def source_date(value):
    return datetime.strptime(value, "%d-%m-%Y %H:%M")


def records():
    with gzip.open(DATA / "Online Retail.csv.gz", "rt", encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


def insert_batches(cur, query, rows, size=1500):
    iterator = iter(rows)
    while batch := list(islice(iterator, size)):
        cur.executemany(query, batch)


def import_source(cn, cur):
    customers, invoices = {}, {}
    total = anonymous = 0
    for r in records():
        total += 1
        if not r["CustomerID"]:
            anonymous += 1
            continue
        cid = int(float(r["CustomerID"]))
        at = source_date(r["InvoiceDate"])
        key = (cid, r["InvoiceNo"])
        invoices[key] = min(at, invoices.get(key, at))
        # Eight customers used multiple countries. Their profile shows the latest recorded country.
        if cid not in customers or at >= customers[cid][0]:
            customers[cid] = (at, r["Country"])
    print(
        f"Importing {len(customers):,} identified customers and {len(invoices):,} invoices ...",
        flush=True,
    )
    insert_batches(
        cur,
        "INSERT INTO customers (customer_id,country,origin) VALUES (%s,%s,'Dataset')",
        ((cid, last[1]) for cid, last in customers.items()),
    )
    insert_batches(
        cur,
        "INSERT INTO invoices (customer_id,invoice_no,invoice_type,invoice_date) VALUES (%s,%s,%s,%s)",
        (
            (cid, inv, "Cancellation" if inv.startswith("C") else "Sale", at)
            for (cid, inv), at in invoices.items()
        ),
    )
    cur.execute("SELECT customer_id,invoice_no,invoice_id FROM invoices")
    ids = {(cid, inv): invoice_id for cid, inv, invoice_id in cur}

    def line_rows():
        for r in records():
            if r["CustomerID"]:
                yield (
                    ids[(int(float(r["CustomerID"])), r["InvoiceNo"])],
                    r["StockCode"],
                    r["Description"],
                    int(r["Quantity"]),
                    r["UnitPrice"],
                    source_date(r["InvoiceDate"]),
                )

    insert_batches(
        cur,
        """INSERT INTO invoice_lines (invoice_id,stock_code,product_name,quantity,unit_price,occurred_at,origin)
                          VALUES (%s,%s,%s,%s,%s,%s,'Dataset')""",
        line_rows(),
    )
    with (MODEL_DIR / "behaviour_customers.csv").open(encoding="utf-8-sig", newline="") as source:
        segments = {int(float(r["CustomerID"])): r for r in csv.DictReader(source)}
    if set(customers) != set(segments):
        raise ValueError(
            "Customer IDs in the supplied transactions and fitted segment export disagree."
        )
    ref = max(value[0] for value in customers.values())
    # Freeze evidence from this import. A later edit to an invoice must never rewrite a saved report.
    read = cn.cursor(dictionary=True, buffered=False)
    read.execute(LINES + " ORDER BY i.customer_id,l.occurred_at,l.line_id")
    snapshots, examples = [], {"High": [], "Medium": [], "Low": []}
    for cid, group in groupby(read, key=lambda line: line["customer_id"]):
        lines = list(group)
        ev = build_evidence(lines)
        s = segments[cid]
        from_features = {key: float(s[key]) if s[key] else None for key in FEATURES}
        label = int(s["segment"])
        ev["behaviour"] = explain(from_features, label)
        snapshots.append(
            (
                cid,
                int(s["Recency"]),
                int(s["Frequency"]),
                sum(max(0, line["quantity"] * line["unit_price"]) for line in lines),
                sum(max(0, -line["quantity"]) for line in lines),
                label,
                ref,
                VERSION,
                pack(ev),
            )
        )
        # Five starter cases have real evidence. Their initial Pending status belongs to this demo.
        priority = ev["priority"]
        if cid in (12346, 16446) or (
            priority != "High" and ev["cancellation"] and len(examples[priority]) < 2
        ):
            examples[priority].append((cid, ev))
    read.close()
    insert_batches(
        cur,
        """INSERT INTO ml_reports (customer_id,recency_days,frequency,monetary,return_quantity,
                       cluster_label,reference_at,model_version,evidence,method)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'Training baseline')""",
        snapshots,
        size=300,
    )
    for cid, ev in examples["High"][:2] + examples["Medium"][:2] + examples["Low"][:1]:
        cur.execute(
            """INSERT INTO reviews (customer_id,priority,reason,evidence,origin,open_since)
                       VALUES (%s,%s,%s,%s,'Starter case',NULL)""",
            (cid, ev["priority"], ev["reason"], pack(ev)),
        )
        cur.execute(
            "INSERT INTO review_events (review_id,event_type,status) VALUES (%s,'Opened','Pending')",
            (cur.lastrowid,),
        )
    cur.execute(
        "INSERT INTO data_imports (source_name,source_rows,imported_lines,skipped_anonymous) VALUES (%s,%s,%s,%s)",
        (IMPORT_NAME, total, total - anonymous, anonymous),
    )
    print(
        f"Imported {total - anonymous:,} lines and {len(snapshots):,} training baselines.",
        flush=True,
    )


def prepare():
    cn = connect()
    cur = cn.cursor(buffered=True)
    locked = False
    try:
        cur.execute("SELECT GET_LOCK(CONCAT(DATABASE(),'.retail_import'),120)")
        locked = cur.fetchone()[0] == 1
        if not locked:
            raise RuntimeError("Another import is still in progress. Retry after it finishes.")
        sql = "\n".join(
            line
            for line in (ROOT / "schema.sql").read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("--")
        )
        for statement in sql.split(";"):
            if statement.strip():
                cur.execute(statement)
        upgrade(cur)
        cur.execute("SELECT 1 FROM data_imports WHERE source_name=%s", (IMPORT_NAME,))
        if not cur.fetchone():
            import_source(cn, cur)
        cn.commit()
        seal_evidence(cur)
    except BaseException:
        cn.rollback()
        raise
    finally:
        if locked:
            cur.execute("SELECT RELEASE_LOCK(CONCAT(DATABASE(),'.retail_import'))")
            cur.fetchone()
        cur.close()
        cn.close()


if __name__ == "__main__":
    prepare()
