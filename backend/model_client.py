"""Assign a behavioural segment locally or through a version-matched model service."""

import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException

from model.inference import CONTRACT, artifacts, predict_cluster

_, METRICS = artifacts()
VERSION = METRICS["version"]


def predict(features):
    endpoint = os.getenv("FASTAPI_ML_URL", "").strip().rstrip("/")
    if not endpoint:
        return local_predict(features)
    url = endpoint if endpoint.endswith("/predict") else endpoint + "/predict"
    req = Request(
        url,
        data=json.dumps(features, allow_nan=False).encode(),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "ngrok-skip-browser-warning": "true",
        },
    )
    try:
        with urlopen(req, timeout=10) as response:
            data = json.load(response)
    except (URLError, OSError, ValueError) as exc:
        if os.getenv("MODEL_FALLBACK", "local") == "local":
            label, method, version = local_predict(features)
            return label, method, "Hosted unavailable · " + version
        raise HTTPException(
            502,
            "The configured model service did not return a prediction. Check its URL and version.",
        ) from exc
    cluster = data.get("predicted_cluster") if isinstance(data, dict) else None
    if (
        type(cluster) is not int
        or not 0 <= cluster < METRICS["selected"]["k"]
        or data.get("algorithm") != "KMeans"
        or data.get("contract") != CONTRACT
        or data.get("model_version") != VERSION
    ):
        raise HTTPException(
            502,
            "The model service returned an incompatible response. Deploy the model from this ZIP.",
        )
    return cluster, "Hosted model", VERSION


def local_predict(features):
    return predict_cluster(features), "Local model", VERSION
