"""Provision a private project instance using an existing MySQL installation."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import mysql.connector

from .db import connect, runtime_dir


def server_binary():
    explicit = os.getenv("MYSQLD_PATH")
    if explicit:
        binary = Path(explicit).expanduser()
        if binary.is_file() and os.access(binary, os.X_OK):
            return binary.resolve()
        raise RuntimeError(
            (
                f"MYSQLD_PATH is not executable: {binary}. Set it to the full path "
                f"of MySQL 8 mysqld, or configure MYSQL_USER for an existing "
                f"server."
            )
        )
    candidate = shutil.which("mysqld")
    if candidate:
        return Path(candidate).resolve()
    if sys.platform == "darwin":
        paths = [Path("/usr/local/mysql/bin/mysqld")]
        for prefix in (Path("/opt/homebrew/opt"), Path("/usr/local/opt")):
            paths.extend(
                prefix / name / "bin/mysqld" for name in ("mysql@8.4", "mysql@8.0", "mysql")
            )
        for binary in paths:
            if binary.is_file() and os.access(binary, os.X_OK):
                return binary.resolve()
    versions = sorted(
        Path(os.getenv("ProgramFiles", "C:/Program Files")).glob(
            "MySQL/MySQL Server */bin/mysqld.exe"
        )
    )
    if not versions:
        raise RuntimeError(
            "Install MySQL Server 8 or configure an existing database in .env. See README.md."
        )
    return versions[-1]


def ready():
    try:
        cn = connect()
        cn.close()
        return True
    except mysql.connector.Error:
        return False


def ensure_mysql(*, disposable=False, socket_path=None):
    if os.getenv("MYSQL_USER"):
        try:
            cn = connect()
            cn.close()
        except mysql.connector.Error as exc:
            raise RuntimeError(
                (
                    f"Cannot connect to configured MySQL: {exc}. Start MySQL 8 and "
                    f"check MYSQL_HOST, MYSQL_PORT, MYSQL_USER and MYSQL_PASSWORD in "
                    f".env."
                )
            ) from exc
        return
    runtime = runtime_dir()
    runtime.mkdir(exist_ok=True)
    config_file = runtime / "mysql.json"
    if not config_file.exists():
        config = {
            "connection": {
                "host": "127.0.0.1",
                "port": int(os.getenv("DEMO_MYSQL_PORT", "33317")),
                "database": "reversal_desk",
                "user": "desk_app",
                "password": secrets.token_hex(24),
            },
            "admin_password": secrets.token_hex(32),
        }
        with config_file.open("x", encoding="utf-8") as out:
            json.dump(config, out)
    config = json.loads(config_file.read_text(encoding="utf-8"))
    if ready():
        return
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", int(config["connection"]["port"])))
        except OSError as exc:
            raise RuntimeError(
                (
                    f"Private MySQL port {config['connection']['port']} is in use but "
                    f"project credentials cannot connect. Stop that service or choose "
                    f"DEMO_MYSQL_PORT before first start; see {runtime / 'mysql.log'}."
                )
            ) from exc
    exe = server_binary()
    datadir = runtime / "mysql-data"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    command = [str(exe), "--no-defaults", f"--basedir={exe.parent.parent}", f"--datadir={datadir}"]
    if os.name != "nt":
        command.append(f"--secure-file-priv={runtime.resolve()}")
        socket_path = socket_path or runtime.resolve() / "mysql.sock"
    log = runtime / "mysql.log"
    needs_accounts = runtime / "mysql-init.sql"
    if not (datadir / "mysql").exists():
        datadir.mkdir(exist_ok=True)
        pwd = config["connection"]["password"]
        needs_accounts.write_text(
            "ALTER USER 'root'@'localhost' IDENTIFIED BY '" + config["admin_password"] + "';\n"
            "CREATE DATABASE IF NOT EXISTS reversal_desk CHARACTER SET utf8mb4;\n"
            "CREATE USER IF NOT EXISTS 'desk_app'@'127.0.0.1' IDENTIFIED BY '" + pwd + "';\n"
            "GRANT ALL ON reversal_desk.* TO 'desk_app'@'127.0.0.1';\n"
            + ("GRANT SHUTDOWN ON *.* TO 'desk_app'@'127.0.0.1';\n" if disposable else ""),
            encoding="utf-8",
        )
        print("Initializing a separate MySQL data directory ...", flush=True)
        with log.open("ab") as output:
            try:
                subprocess.run(
                    command + ["--initialize-insecure", "--console"],
                    stdout=output,
                    stderr=output,
                    check=True,
                    creationflags=flags,
                )
            except (subprocess.CalledProcessError, OSError) as exc:
                raise RuntimeError(
                    (
                        f"MySQL initialization failed. Check permissions and antivirus for "
                        f"{datadir}, then read {log}. Set MYSQLD_PATH if MySQL is "
                        f"installed elsewhere."
                    )
                ) from exc
    args = command + [
        "--bind-address=127.0.0.1",
        "--skip-name-resolve",
        "--mysqlx=OFF",
        f"--port={config['connection']['port']}",
        "--innodb-buffer-pool-size=128M",
        "--max-connections=40",
        "--skip-log-bin",
        "--console",
    ]
    if socket_path is not None:
        args.extend([f"--socket={socket_path}", f"--pid-file={runtime / 'mysql.pid'}"])
    if needs_accounts.exists():
        args.append(f"--init-file={needs_accounts}")
    with log.open("ab") as output:
        try:
            proc = subprocess.Popen(
                args, stdin=subprocess.DEVNULL, stdout=output, stderr=output, creationflags=flags
            )
        except OSError as exc:
            raise RuntimeError(
                f"Cannot run {exe}. Check execute permissions or antivirus, then read {log}."
            ) from exc
    for _ in range(80):
        if ready():
            needs_accounts.unlink(missing_ok=True)
            print(f"MySQL is ready on loopback port {config['connection']['port']}.", flush=True)
            return proc
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    raise RuntimeError(
        f"MySQL could not start. Check {log} and whether the configured port is available."
    )


if __name__ == "__main__":
    ensure_mysql()
