"""Check prerequisites or start the MySQL-backed analyst workspace on localhost."""

import argparse
import importlib
import os
import socket
import sys


def port_available(port):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _private_mysql_ready():
    try:
        from backend.local_mysql import ready

        return ready()
    except (ImportError, RuntimeError, OSError, ValueError):
        return False


def check(port):
    from backend.db import load_env

    load_env()
    checks = [("Python 3.11 or later", sys.version_info >= (3, 11), "Install Python 3.11+.")]
    for name in (
        "fastapi",
        "uvicorn",
        "mysql.connector",
        "sklearn",
        "pandas",
        "joblib",
        "multipart",
    ):
        try:
            importlib.import_module(name)
            checks.append((name, True, ""))
        except (ImportError, RuntimeError) as exc:
            checks.append(
                (name, False, f"Run {sys.executable} -m pip install -r requirements.txt ({exc})")
            )
    if os.getenv("MYSQL_USER"):
        checks.append(("MySQL connection", True, "Configured; connection tested during startup."))
    else:
        try:
            from backend.local_mysql import server_binary

            binary = server_binary()
            binary_ok = binary.is_file()
        except (ImportError, RuntimeError, OSError):
            binary_ok = False
        checks.append(
            (
                "MySQL server binary",
                binary_ok,
                (
                    "Install MySQL Server 8 or set MYSQLD_PATH; alternatively configure "
                    "MYSQL_USER for an existing server."
                ),
            )
        )
        import json

        from backend.db import runtime_dir

        config = runtime_dir() / "mysql.json"
        mysql_port = int(os.getenv("DEMO_MYSQL_PORT", "33317"))
        if config.is_file():
            mysql_port = int(json.loads(config.read_text())["connection"]["port"])
        checks.append(
            (
                f"Private MySQL port {mysql_port}",
                port_available(mysql_port) or (config.is_file() and _private_mysql_ready()),
                f"Free port {mysql_port} or set DEMO_MYSQL_PORT to an unused port before first start.",
            )
        )
    checks.append(
        (
            f"Web port {port}",
            port_available(port),
            f"Stop the process on port {port} or run python start.py --port OTHER_PORT.",
        )
    )
    for label, ok, next_step in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f" — {next_step}" if not ok else ""))
    return all(ok for _, ok, _ in checks)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check", action="store_true", help="Check prerequisites without importing data"
    )
    parser.add_argument(
        "--prepare-only", action="store_true", help="Create schema and import data, then exit"
    )
    parser.add_argument("--port", type=int, default=int(os.getenv("REVERSE_DESK_PORT", "8765")))
    args = parser.parse_args()
    if args.check:
        return 0 if check(args.port) else 1
    if not port_available(args.port) and not args.prepare_only:
        print(
            f"Web port {args.port} is occupied. Stop that server or run python start.py --port OTHER_PORT.",
            file=sys.stderr,
        )
        return 1
    try:
        from backend.import_data import prepare
        from backend.local_mysql import ensure_mysql

        ensure_mysql()
        prepare()
        if not args.prepare_only:
            import uvicorn

            print(f"Open Reversal Desk at http://127.0.0.1:{args.port}", flush=True)
            uvicorn.run("app:app", host="127.0.0.1", port=args.port, log_level="info")
    except (RuntimeError, OSError, ValueError) as exc:
        print(
            (
                f"Startup failed: {exc}\nRun python start.py --check, then see "
                f"README.md setup. MySQL startup logs: .runtime/mysql.log"
            ),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
