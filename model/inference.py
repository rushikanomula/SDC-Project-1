"""Load and apply the same exported K-Means model in the desk and the HTTP service."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from .behaviour import FEATURES

MODEL_DIR = Path(__file__).resolve().parent
CONTRACT = "retail-behaviour-v1"


def fingerprint(weights_bytes):
    return hashlib.sha256(CONTRACT.encode() + weights_bytes).hexdigest()[:16]


@lru_cache(maxsize=1)
def artifacts():
    raw = (MODEL_DIR / "behaviour_weights.json").read_bytes()
    weights = json.loads(raw)
    metrics = json.loads((MODEL_DIR / "behaviour_metrics.json").read_text(encoding="utf-8"))
    if metrics["version"] != fingerprint(raw) or list(FEATURES) != metrics["features"]:
        raise RuntimeError("The model weights and metrics must come from the same training run.")
    return weights, metrics


def distances(features):
    weights, _ = artifacts()
    raw = np.array([features[key] for key in FEATURES], dtype=float)
    filled = np.where(np.isnan(raw), weights["impute"], raw)
    scaled = np.clip((np.log1p(filled) - weights["mean"]) / weights["scale"], -3, 3)
    return np.linalg.norm(weights["centres"] - scaled, axis=1)


def predict_cluster(features):
    return int(np.argmin(distances(features)))
