"""Use the supplied prediction service or the same fitted artifacts, exactly once per analysis."""

import hashlib
import json
import os
from functools import lru_cache
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException

from .db import ROOT

FEATURES = ("Recency", "Frequency", "Monetary", "ReturnQuantity")
MODEL_DIR = ROOT / "model"
METRICS = json.loads((MODEL_DIR / "evaluation_metrics.json").read_text(encoding="utf-8"))
fingerprint = hashlib.sha256()
for artifact in ("scaler.joblib", "kmeans_model.joblib"):
    fingerprint.update((MODEL_DIR / artifact).read_bytes())
VERSION = "KMeans + RobustScaler · " + fingerprint.hexdigest()[:12]


@lru_cache(maxsize=1)
def fitted():
    import joblib

    scaler = joblib.load(MODEL_DIR / "scaler.joblib")
    model = joblib.load(MODEL_DIR / "kmeans_model.joblib")
    if tuple(scaler.feature_names_in_) != FEATURES or model.n_clusters != 2:
        raise RuntimeError(
            "The supplied artifacts do not match the four-feature segmentation contract."
        )
    return scaler, model


def predict(features):
    endpoint = os.getenv("FASTAPI_ML_URL", "").strip().rstrip("/")
    if endpoint:
        url = endpoint if endpoint.endswith("/predict") else endpoint + "/predict"
        req = Request(
            url,
            data=json.dumps(features).encode(),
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
        except (URLError, HTTPError, OSError, ValueError) as exc:
            if os.getenv("MODEL_FALLBACK", "local") == "local":
                label, method, version = local_predict(features)
                return label, method, "Hosted unavailable · " + version
            raise HTTPException(
                502,
                (
                    "The configured model service did not return a prediction. Check its URL "
                    "and availability, then retry."
                ),
            ) from exc
        cluster = data.get("predicted_cluster") if isinstance(data, dict) else None
        if (
            type(cluster) is not int
            or cluster not in (0, 1)
            or data.get("algorithm", "KMeans") != "KMeans"
        ):
            raise HTTPException(
                502, "The model service returned an invalid K-Means response. No report was saved."
            )
        # The supplied remote contract has no version field. Never assign it a local file fingerprint.
        return (
            cluster,
            "Hosted model",
            str(data.get("model_version") or "Hosted KMeans · version unreported")[:100],
        )
    return local_predict(features)


def local_predict(features):
    import pandas as pd

    scaler, model = fitted()
    frame = pd.DataFrame([[features[k] for k in FEATURES]], columns=FEATURES)
    return int(model.predict(scaler.transform(frame))[0]), "Local model", VERSION
