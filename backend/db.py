"""One MySQL transaction per unit of work, including related history entries."""

import json
import os
from urllib.parse import unquote, urlsplit
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import mysql.connector

actor_id = ContextVar("actor_id", default=None)

ROOT = Path(__file__).resolve().parents[1]


def runtime_dir():
    return Path(os.getenv("REVERSAL_DESK_RUNTIME", ROOT / ".runtime"))


def load_env():
    file = ROOT / ".env"
    if file.is_file():
        for raw in file.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_env()


def settings():
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        parsed = urlsplit(database_url)
        if parsed.scheme not in ("mysql", "mysql+mysqlconnector") or not parsed.hostname:
            raise ValueError("DATABASE_URL must be a MySQL connection URL")
        return dict(
            host=parsed.hostname,
            port=parsed.port or 3306,
            user=unquote(parsed.username or ""),
            password=unquote(parsed.password or ""),
            database=unquote(parsed.path.lstrip("/")),
        )
    if not os.environ.get("MYSQL_USER"):
        config = runtime_dir() / "mysql.json"
        if not config.exists():
            raise RuntimeError(
                "Start the project with python start.py or configure MYSQL_USER in .env."
            )
        # Bootstrap the private instance's generated credentials into this process only.
        private = json.loads(config.read_text(encoding="utf-8"))["connection"]
        for key, value in private.items():
            os.environ["MYSQL_" + key.upper()] = str(value)
    return dict(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.environ["MYSQL_USER"],
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "reversal_desk"),
    )


def connect():
    return mysql.connector.connect(
        **settings(), connection_timeout=8, charset="utf8mb4", time_zone="+00:00", autocommit=False
    )


@contextmanager
def transaction():
    cn = connect()
    cur = cn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("SET @desk_actor_id=%s", (actor_id.get(),))
        yield cur
        cn.commit()
    except BaseException:
        cn.rollback()
        raise
    finally:
        cur.close()
        cn.close()


def one(cur, query, params=()):
    cur.execute(query, params)
    return cur.fetchone()


def all_rows(cur, query, params=()):
    cur.execute(query, params)
    return cur.fetchall()


def json_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(type(value).__name__)


def pack(value):
    return json.dumps(value, default=json_value, ensure_ascii=False)


def unpack(row):
    if row and isinstance(row.get("evidence"), (str, bytes)):
        row["evidence"] = json.loads(row["evidence"])
    return row
