"""Restore a complete Reversal Desk MySQL snapshot on another Windows computer."""

import argparse
import os
import subprocess
from pathlib import Path

from backend.db import settings
from backend.local_mysql import ensure_mysql, server_binary

parser = argparse.ArgumentParser()
parser.add_argument("--confirm-replace-existing", action="store_true")
args = parser.parse_args()
if not args.confirm_replace_existing:
    parser.error(
        "Pass --confirm-replace-existing to restore the packaged snapshot. Existing Reversal Desk records will be replaced."
    )
ensure_mysql()
config = settings()
client = server_binary().with_name("mysql.exe")
backup = Path(__file__).resolve().parents[1] / "Reversal-Desk-Database.sql"
if not client.exists() or not backup.is_file():
    parser.error("MySQL client or packaged database snapshot is missing.")
env = os.environ.copy()
env["MYSQL_PWD"] = config["password"]
with backup.open("rb") as snapshot:
    subprocess.run(
        [
            str(client),
            "--no-defaults",
            "--default-character-set=utf8mb4",
            "--host",
            config["host"],
            "--port",
            str(config["port"]),
            "--user",
            config["user"],
            config["database"],
        ],
        stdin=snapshot,
        env=env,
        check=True,
    )
print("Reversal Desk records restored.")
