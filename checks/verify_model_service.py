"""Exercise the supplied FastAPI contract on loopback, plus unavailable/invalid remote responses."""

import io
import json
import os
import socket
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import uvicorn
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.model_client import local_predict, predict
from backend.reports import analyze, list_reports
from model.main import app as supplied_api


@contextmanager
def local_model_service():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(supplied_api, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(5)


def main():
    features = {
        "Recency": 325,
        "Frequency": 2,
        "CancelledValueRate": 1,
        "UnitReturnRate": 1,
        "CancellationInvoiceRate": 0.5,
        "RapidPairs": 1,
    }
    with (
        local_model_service() as base,
        patch.dict(os.environ, {"FASTAPI_ML_URL": base + "/predict", "MODEL_FALLBACK": "error"}),
    ):
        assert predict(features)[:2] == (local_predict(features)[0], "Hosted model")
        with urlopen(base + "/metrics", timeout=10) as response:
            assert json.load(response)["held_out"]["customers"] == 875
        partial = Request(
            base + "/predict",
            data=b'{"Recency":325,"Frequency":2}',
            headers={"Content-Type": "application/json"},
        )
        try:
            urlopen(partial, timeout=10)
        except HTTPError as err:
            assert err.code == 422
        else:
            raise AssertionError("A partial feature request unexpectedly succeeded.")
        print("PASS  Behaviour FastAPI /predict, /metrics and missing-input validation.")
        before = list_reports(12346)["items"]
        malformed = io.BytesIO(b'{"predicted_cluster":7,"algorithm":"KMeans"}')
        for stub in ({"side_effect": URLError("offline")}, {"return_value": malformed}):
            with patch("backend.model_client.urlopen", **stub):
                try:
                    analyze(12346)
                except HTTPException as err:
                    assert err.status_code == 502
                else:
                    raise AssertionError("A failed or invalid model response produced a report.")
        assert list_reports(12346)["items"] == before
        print("PASS  Offline and malformed remote responses create no snapshot.")


if __name__ == "__main__":
    main()
