"""Exercise the HTTP workflow in an isolated temporary MySQL instance."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import mysql.connector
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app
from backend.db import ROOT, connect, transaction
from backend.local_mysql import ensure_mysql
from backend.migrations import seal_evidence, upgrade
from checks.verify_model_service import local_model_service


@contextmanager
def scratch_database():
    runtime = (ROOT / ".runtime").resolve()
    runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qa-mysql-", dir=runtime) as temp:
        assert Path(temp).resolve().parent == runtime
        with socket.socket() as port_probe:
            port_probe.bind(("127.0.0.1", 0))
            port = port_probe.getsockname()[1]
        env = {
            "REVERSAL_DESK_RUNTIME": temp,
            "MYSQL_USER": "",
            "DEMO_MYSQL_PORT": str(port),
            "FASTAPI_ML_URL": "",
        }
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, env))
            private_socket = None
            if os.name == "posix":
                short_dir = stack.enter_context(
                    tempfile.TemporaryDirectory(prefix="rd-qa-", dir="/tmp")
                )
                private_socket = Path(short_dir) / "mysql.sock"
            server = ensure_mysql(disposable=True, socket_path=private_socket)
            verified_server = False
            try:
                with transaction() as cursor:
                    cursor.execute(
                        "SELECT @@datadir AS datadir, @@port AS port, VERSION() AS version"
                    )
                    info = cursor.fetchone()
                    expected_dir = (Path(temp) / "mysql-data").resolve()
                    if Path(info["datadir"]).resolve() != expected_dir or int(info["port"]) != port:
                        raise RuntimeError("The connection did not reach the isolated test server.")
                    verified_server = True
                    print("MySQL server version", info["version"], flush=True)
                seed_fixture()
                yield
            finally:
                # MySQL on Windows can have a monitor plus a worker. A SQL shutdown releases both.
                if server is not None:
                    try:
                        if verified_server:
                            cn = connect()
                            try:
                                cn.cursor().execute("SHUTDOWN")
                            finally:
                                cn.close()
                        else:
                            server.terminate()
                    finally:
                        try:
                            server.wait(timeout=30)
                        except subprocess.TimeoutExpired:
                            server.kill()
                            server.wait()


def seed_fixture():
    cn = connect()
    cur = cn.cursor(buffered=True)
    try:
        source = "\n".join(
            line
            for line in (ROOT / "schema.sql").read_text().splitlines()
            if not line.lstrip().startswith("--")
        )
        for stmt in source.split(";"):
            if stmt.strip():
                cur.execute(stmt)
        upgrade(cur)
        cur.execute(
            "INSERT INTO customers VALUES (12346,'United Kingdom','Dataset'),(90001,NULL,'Dataset')"
        )
        cur.execute(
            """INSERT INTO invoices (invoice_id,customer_id,invoice_no,invoice_type,invoice_date) VALUES
                       (1,12346,'541431','Sale','2011-01-18 10:01'),(2,12346,'C541433','Cancellation','2011-01-18 10:17'),
                       (3,90001,'TEST','Sale','2011-12-09 12:50')"""
        )
        cur.execute(
            """INSERT INTO invoice_lines (invoice_id,stock_code,product_name,quantity,unit_price,occurred_at,origin) VALUES
                 (1,'23166','MEDIUM CERAMIC TOP STORAGE JAR',74215,1.04,'2011-01-18 10:01','Dataset'),
                 (2,'23166','MEDIUM CERAMIC TOP STORAGE JAR',-74215,1.04,'2011-01-18 10:17','Dataset'),
                 (3,'TEST-A','Test line A',1,35.5,'2011-12-09 12:50','Dataset'),
                 (3,'TEST-B','Test line B',2,35.5,'2011-12-09 12:50','Dataset')"""
        )
        cn.commit()
        for table in ("invoices", "invoice_lines"):
            cur.execute(
                f"CREATE TRIGGER desk_keep_{table}_insert BEFORE INSERT ON {table} FOR EACH ROW "
                "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Original ledger insert guard'"
            )
        seal_evidence(cur)
        seal_evidence(cur)
    finally:
        cur.close()
        cn.close()


@contextmanager
def web_server():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(150):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            yield "http://127.0.0.1:" + str(port)
        finally:
            server.should_exit = True
            thread.join(5)


def verify(base):
    def call(path, method="GET", data=None, expected=200):
        req = Request(
            base + "/api" + path,
            method=method,
            data=None if data is None else json.dumps(data).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(req, timeout=60) as response:
                status, body = response.status, json.load(response)
        except HTTPError as error:
            status, body = error.code, json.load(error)
        assert status == expected, (path, method, status, expected, body)
        return body

    overview = call("/overview")
    assert int(overview["totals"]["sales"]) == 2 and int(overview["totals"]["cancellations"]) == 1
    insight = call("/insights")
    assert int(insight["totals"]["cancellations"]) == 1 and len(insight["heatmap"]["rows"]) == 7
    assert all(p["cancelled_value"] > 0 for p in insight["products"])
    call("/insights?start=2011-02-01&end=2011-01-01", expected=422)
    assert "items" in call("/attention")
    for grain in ("weekly", "monthly"):
        for field in ("sales", "cancellations"):
            assert sum(int(p[field]) for p in overview[grain]["points"]) == int(
                overview["totals"][field]
            )
    cp = "/customers/12346"
    path = cp + "/comparisons"
    event = call(path)["events"][0]
    replay = call(path, "POST", {"invoice": event["invoice_no"], "at": event["occurred_at"]}, 201)
    for key, frequency, quantity, cluster in [("before", 1, 0, 2), ("after", 2, 74215, 0)]:
        assert replay[key]["inputs"] == dict(
            Recency=0, Frequency=frequency, Monetary=77183.6, ReturnQuantity=quantity
        )
        assert replay[key]["cluster"] == replay["behaviour"][key]["label"] == cluster
        assert replay[key]["model_inputs"]["CancelledValueRate"] == int(key == "after")
    assert replay["evidence"]["sale"]["invoice_no"] == "541431"
    call(path, "POST", {"invoice": "541431", "at": "2011-01-18T10:01:00"}, 422)
    stored = call(path)["items"]
    assert len(stored) == 1 and stored[0]["after"] == replay["after"]
    lines = call(cp + "/orders")
    assert {Decimal(str(r["line_value"])) for r in lines["items"]} == {
        Decimal("77183.60"),
        Decimal("-77183.60"),
    }
    assert all(
        r["minutes"] == 16 and r["possible_pair"] == ["541431", "C541433"] for r in lines["items"]
    )
    assert Decimal(str(lines["net_retained"])) == 0
    assert Decimal(str(call("/customers/90001/orders?size=1&page=2")["net_retained"])) == Decimal(
        "106.50"
    )
    call(cp + "/orders", "POST", {}, 405)
    call("/orders/1", "PUT", {}, 404)
    call("/orders/1", "DELETE", expected=404)
    call(cp, "DELETE", expected=409)
    print("PASS  Insights hotspots, date validation and Needs attention panel.")
    print(
        "PASS  Distinct invoices, signed values, net across pages, timed pairs and read-only order API."
    )
    for sql in (
        "UPDATE invoice_lines SET quantity=4 WHERE line_id=1",
        "DELETE FROM invoices WHERE invoice_id=1",
        "INSERT INTO invoice_lines (invoice_id,stock_code,product_name,quantity,unit_price,occurred_at) "
        "VALUES (1,'X','forged',1,1,'2011-01-18 10:00')",
    ):
        try:
            with transaction() as cursor:
                cursor.execute(sql)
        except mysql.connector.Error as err:
            assert err.errno == 1644, err
        else:
            raise AssertionError("An invoice-log mutation was accepted.")
    call("/customers", "POST", {"customer_id": 98901}, 201)
    call("/customers", "POST", {"customer_id": 98901}, 409)
    call("/customers/98901", "PUT", {"country": "Test country"})
    assert call("/customers?q=98901")["items"][0]["country"] == "Test country"
    call("/customers/98901/analyze", "POST", expected=422)
    call("/customers/98901", "DELETE")
    print("PASS  MySQL guards, unused-profile CRUD and empty-history handling.")

    report = call(cp + "/analyze", "POST", expected=201)
    assert (
        report["recency_days"],
        report["frequency"],
        Decimal(str(report["monetary"])),
        report["return_quantity"],
        report["cluster_label"],
    ) == (325, 2, Decimal("77183.60"), 74215, 0)
    with (
        local_model_service() as model_url,
        patch.dict(os.environ, {"FASTAPI_ML_URL": model_url + "/predict"}),
    ):
        again = call(cp + "/analyze", "POST", expected=201)
    assert again["method"] == "Hosted model" and again["cluster_label"] == report["cluster_label"]
    assert again["report_id"] != report["report_id"] and call(cp + "/reports")["items"][1] == report
    case = call(
        "/reviews",
        "POST",
        {"customer_id": 12346, "note": "Compare the two invoices.", "refund_amount": "12.50"},
        201,
    )
    rid = case["review_id"]
    rp = f"/reviews/{rid}"
    requests = call(cp + "/orders")["refund_requests"]
    assert len(requests) == 1 and requests[0]["review_id"] == rid
    assert Decimal(str(requests[0]["amount"])) == Decimal("12.50")
    assert case["priority"] == "High" and case["decision"] is None
    # Age the isolated fixture to exercise the human-readable SLA intervals without a long wait.
    with transaction() as cursor:
        cursor.execute(
            "UPDATE reviews SET open_since=UTC_TIMESTAMP(6)-INTERVAL 135 MINUTE WHERE review_id=%s",
            (rid,),
        )
    case = call(rp)
    assert 8100 <= int(case["sla_seconds"]) < 8130
    call(rp + "/archive", "POST", {"expected_update": case["updated_at"]}, 409)
    call(rp, "PUT", {"status": "Closed", "expected_update": case["updated_at"]}, 422)
    edit = {
        "status": "Investigating",
        "decision": "Needs follow-up",
        "note": "Checked quantities.",
        "expected_update": case["updated_at"],
    }
    case = call(rp, "PUT", edit)
    call(rp, "PUT", edit, 409)
    case = call(rp + "/notes", "POST", {"note": "Compare timing."}, 201)
    ep = rp + "/notes/" + str(case["history"][0]["event_id"])
    case = call(ep, "PUT", {"note": "Verified the 16-minute interval."})
    assert case["history"][0]["note"] == "Compare timing."
    call(ep, "PUT", {"note": "Stale edit"}, 409)
    version = case["history"][0]["revisions"][-1]["revision_id"]
    case = call(ep + "?expected_revision=" + str(version), "DELETE")
    assert case["history"][0]["current_note"] is None and len(case["history"][0]["revisions"]) == 2
    assert call("/reviews?status=Investigating&priority=High&q=C541433&sort=oldest")["total"] == 1
    print("PASS  Immutable report snapshots, rule priority, SLA age, notes and correction history.")

    def change_status(case, status, disposition=None):
        return call(
            rp,
            "PUT",
            {"status": status, "disposition": disposition, "expected_update": case["updated_at"]},
        )

    case = change_status(case, "Closed", "Product issue")
    assert case["open_since"] is None and case["closed_at"] and int(case["sla_seconds"]) >= 8100
    closed_age = case["sla_seconds"]
    case = change_status(case, "Investigating")
    assert (
        case["open_since"]
        and case["disposition"] is None
        and int(case["sla_seconds"]) >= int(closed_age)
    )
    case = change_status(case, "Closed", "Benign mistake")
    case = call(rp + "/archive", "POST", {"expected_update": case["updated_at"]})
    assert case["archived_at"] and case["history"][0]["event_type"] == "Archived"
    assert (
        case["history"][0]["disposition"] == "Benign mistake"
        and case["latest_report"]["report_id"] == again["report_id"]
    )
    assert call("/reviews")["total"] == 0 and call("/reviews?scope=archived&q=12346")["total"] == 1
    assert not call("/overview")["cases"] and call(cp + "/reports")["cases"][0]["archived_at"]
    call(rp, "DELETE", expected=405)
    call(rp + "/notes", "POST", {"note": "Late edit"}, 409)
    call(rp, "PUT", {"status": "Pending", "expected_update": case["updated_at"]}, 409)
    call(cp, "DELETE", expected=409)
    call("/reports/" + str(again["report_id"]), "DELETE")
    assert call(rp)["latest_report"]["report_id"] == again["report_id"]
    assert (
        call(rp + "/archive", "POST", {"expected_update": case["updated_at"]})["history"]
        == case["history"]
    )
    try:
        with transaction() as cursor:
            cursor.execute("UPDATE reviews SET status='Pending' WHERE review_id=%s", (rid,))
    except mysql.connector.Error as err:
        assert err.errno == 1644, err
    else:
        raise AssertionError("An archived case accepted a direct status change.")
    print(
        "PASS  Closure reasons, paused/reopened SLA, searchable read-only archives and retained evidence."
    )


def verify_upload(base):
    # This check uses the disposable instance created by scratch_database().
    boundary = "ReversalDeskTest"
    csv_data = (ROOT / "data/import-example.csv").read_bytes()
    prefix = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
        'filename="example.csv"\r\nContent-Type: text/csv\r\n\r\n'
    ).encode()
    suffix = f"\r\n--{boundary}--\r\n".encode()

    def upload(contents):
        req = Request(
            base + "/api/imports",
            data=prefix + contents + suffix,
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
        )
        with urlopen(req, timeout=30) as result:
            return json.load(result)

    first = upload(csv_data)
    assert (first["new_invoices"], first["new_lines"], first["new_customers"]) == (2, 2, 1)
    repeated = upload(csv_data)
    assert repeated["new_lines"] == 0 and repeated["existing_lines"] == 2
    bad = csv_data.replace(b"DEMO-71001", b"OTHER-71001") + b"bad,row\n"
    try:
        upload(bad)
    except HTTPError as error:
        assert error.code == 422
    else:
        raise AssertionError("Invalid invoice data was accepted")
    with transaction() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM invoices WHERE customer_id=71001")
        assert cur.fetchone()["n"] == 2
    print("PASS  CSV import, duplicate upload and atomic validation failure.")


if __name__ == "__main__":
    with scratch_database(), web_server() as base:
        verify(base)
        verify_upload(base)
    print("PASS  Isolated test database removed.")
