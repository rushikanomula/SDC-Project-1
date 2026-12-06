"""Serve customer behaviour segments with FastAPI."""

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from .behaviour import FEATURES
from .inference import CONTRACT, artifacts, predict_cluster

_, METRICS = artifacts()
app = FastAPI(
    title="Reversal Desk Customer Behaviour API",
    description="Assign an observed customer history to a descriptive K-Means segment.",
    version="2.0.0",
)


class CustomerInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    Recency: float = Field(ge=0, description="Days since latest observed activity")
    Frequency: int = Field(ge=1, description="Distinct invoices observed")
    CancelledValueRate: float | None = Field(
        ge=0,
        description="Negative line value divided by positive line value, or null without positive value",
    )
    UnitReturnRate: float | None = Field(
        ge=0, description="Negative units divided by positive units, or null with no positive units"
    )
    CancellationInvoiceRate: float = Field(ge=0, le=1, description="Cancellation invoice share")
    RapidPairs: int = Field(ge=0, description="Same-stock, equal-quantity pairs within one hour")


@app.get("/")
def home():
    return {
        "message": "Customer behaviour segmentation API is running",
        "documentation": "/docs",
        "health": "/health",
        "prediction": "/predict",
    }


@app.get("/health")
def health():
    return {
        "status": "running",
        "model_version": METRICS["version"],
        "contract": CONTRACT,
        "model": "KMeans",
        "clusters": METRICS["selected"]["k"],
        "features": FEATURES,
    }


@app.post("/predict")
def predict_customer_cluster(customer: CustomerInput):
    cluster = predict_cluster(customer.model_dump())
    return {
        "predicted_cluster": cluster,
        "segment_name": METRICS["names"][str(cluster)],
        "model_version": METRICS["version"],
        "contract": CONTRACT,
        "algorithm": "KMeans",
        "note": "A descriptive segment for the supplied history.",
    }


@app.get("/metrics")
def get_training_metrics():
    return METRICS
