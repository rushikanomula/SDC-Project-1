#!/bin/bash
set -e
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install -r requirements.txt
if [[ -z "${MYSQL_USER:-}" ]] && ! grep -Eq '^MYSQL_USER=.+' .env 2>/dev/null; then
    export MYSQL_USER=root
    read -rsp "MySQL password for root (input stays hidden): " MYSQL_PASSWORD
    echo
    export MYSQL_PASSWORD
fi
exec .venv/bin/python -u - <<'PY'
import socket, threading, webbrowser
from backend.local_mysql import ensure_mysql
from backend.import_data import prepare
import uvicorn
ensure_mysql()
prepare()
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0))
    sock.listen(128)
    port=sock.getsockname()[1]
    url=f"http://127.0.0.1:{port}/"
    from app import app
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port))
    def open_when_ready():
        import time
        while not server.started and not server.should_exit:
            time.sleep(.2)
        if server.started:
            print("Open Reversal Desk at",url,flush=True)
            webbrowser.open(url)
    threading.Thread(target=open_when_ready,daemon=True).start()
    server.run(sockets=[sock])
PY
