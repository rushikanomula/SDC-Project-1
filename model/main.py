"""FastAPI application serving the trained K-Means customer clustering model.

Run after training: python -m uvicorn main:app --reload
"""

import hashlib
import json
import os
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, Field

BASE_DIR = Path(os.environ.get("MODEL_DIR", Path(__file__).resolve().parent))
VERSION = hashlib.sha256(
    b"".join((BASE_DIR / name).read_bytes() for name in ("scaler.joblib", "kmeans_model.joblib"))
).hexdigest()[:12]
FEATURES = ["Recency", "Frequency", "Monetary", "ReturnQuantity"]

kmeans = joblib.load(BASE_DIR / "kmeans_model.joblib")
scaler = joblib.load(BASE_DIR / "scaler.joblib")

if hasattr(scaler, "feature_names_in_") and list(scaler.feature_names_in_) != FEATURES:
    raise RuntimeError("Scaler features do not match the FastAPI request format")
if hasattr(kmeans, "n_features_in_") and kmeans.n_features_in_ != len(FEATURES):
    raise RuntimeError("K-Means model feature count does not match API inputs")

app = FastAPI(
    title="Product Return & Cancellation Pattern Analysis API",
    description=(
        "Assign customers to K-Means segments using Recency, Frequency, "
        "Monetary and ReturnQuantity. This is clustering, not a direct "
        "return/cancellation prediction or a probability estimate."
    ),
    version="1.0.0",
)


class CustomerInput(BaseModel):
    Recency: float = Field(ge=0, allow_inf_nan=False, description="Days since latest transaction")
    Frequency: int = Field(ge=1, description="Number of distinct invoices")
    Monetary: float = Field(
        ge=0, allow_inf_nan=False, description="Total positive transaction amount"
    )
    ReturnQuantity: float = Field(
        ge=0, allow_inf_nan=False, description="Absolute sum of negative quantities"
    )


@app.get("/")
def home():
    return {
        "message": "K-Means customer segmentation API is running",
        "documentation": "/docs",
        "health": "/health",
        "prediction": "/predict",
    }


@app.get("/health")
def health():
    return {
        "status": "running",
        "model_version": VERSION,
        "model": "KMeans",
        "clusters": int(kmeans.n_clusters),
        "features": FEATURES,
    }


@app.post("/predict")
def predict_customer_cluster(customer: CustomerInput):
    input_dict = customer.model_dump()
    data = pd.DataFrame([[input_dict[feature] for feature in FEATURES]], columns=FEATURES)
    scaled = scaler.transform(data)
    cluster = int(kmeans.predict(scaled)[0])
    return {
        "predicted_cluster": cluster,
        "model_version": VERSION,
        "algorithm": "KMeans",
        "note": "Cluster membership is not a cancellation probability or classification.",
    }


@app.get("/metrics")
def get_training_metrics():
    path = BASE_DIR / "evaluation_metrics.json"
    if not path.is_file():
        return {"message": "Metrics not available; run train_model.py first."}
    return json.loads(path.read_text(encoding="utf-8"))
