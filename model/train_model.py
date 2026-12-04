"""Train the K-Means customer-segmentation model from the Online Retail dataset.

Uses robust scaling and evaluates cluster separation with silhouette score.
Run: python train_model.py
"""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.model_selection import KFold
from sklearn.preprocessing import RobustScaler

FEATURES = ["Recency", "Frequency", "Monetary", "ReturnQuantity"]


def build_customer_features(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    required = {"CustomerID", "InvoiceNo", "InvoiceDate", "Quantity", "UnitPrice"}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"Missing required CSV columns: {', '.join(sorted(missing))}")

    df["CustomerID"] = pd.to_numeric(df["CustomerID"], errors="coerce")
    df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce")
    df["UnitPrice"] = pd.to_numeric(df["UnitPrice"], errors="coerce")
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"], dayfirst=True, errors="coerce")
    df = df.dropna(subset=["CustomerID", "InvoiceDate", "Quantity", "UnitPrice"])
    if df.empty:
        raise ValueError("The dataset has no usable rows after cleaning.")

    df["TotalAmount"] = df["Quantity"] * df["UnitPrice"]
    reference_date = df["InvoiceDate"].max()

    customer = (
        df.groupby("CustomerID")
        .agg(
            Recency=("InvoiceDate", lambda x: (reference_date - x.max()).days),
            Frequency=("InvoiceNo", "nunique"),
            Monetary=("TotalAmount", lambda x: x[x > 0].sum()),
            ReturnQuantity=("Quantity", lambda x: abs(x[x < 0].sum())),
        )
        .reset_index()
    )
    return customer


def cluster_sizes(labels):
    return {
        str(int(label)): int(count)
        for label, count in pd.Series(labels).value_counts().sort_index().items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train K-Means on Online Retail data")
    parser.add_argument("--csv", type=Path, default=Path(__file__).with_name("Online Retail.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--clusters", type=int, default=2)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    customer = build_customer_features(args.csv)
    X = customer[FEATURES].replace([np.inf, -np.inf], np.nan)
    X = X.fillna(X.median())
    if X.isna().any().any():
        raise ValueError("Some features remain missing after median imputation.")
    if not 2 <= args.clusters < len(X):
        raise ValueError("Number of clusters must be >= 2 and < number of customers")

    scaler = RobustScaler()
    X_scaled = scaler.fit_transform(X)
    kmeans = KMeans(n_clusters=args.clusters, random_state=42, n_init=10)
    labels = kmeans.fit_predict(X_scaled)
    if len(set(labels)) < 2:
        raise ValueError("Model found fewer than two distinct clusters")

    folds = []
    if len(X) >= 5 and args.clusters <= len(X) - (len(X) + 4) // 5:
        for train, test in KFold(n_splits=5, shuffle=True, random_state=42).split(X):
            fold_scaler = RobustScaler()
            fold_model = KMeans(n_clusters=args.clusters, random_state=42, n_init=10)
            fold_model.fit(fold_scaler.fit_transform(X.iloc[train]))
            test_features = fold_scaler.transform(X.iloc[test])
            predictions = fold_model.predict(test_features)
            score = None
            if 2 <= np.unique(predictions).size < len(predictions):
                score = round(float(silhouette_score(test_features, predictions)), 6)
            folds.append({"silhouette_score": score, "cluster_sizes": cluster_sizes(predictions)})

    metrics = {
        "algorithm": "KMeans",
        "preprocessing": "RobustScaler",
        "n_clusters": args.clusters,
        "customers": len(customer),
        "features": FEATURES,
        "silhouette_score": round(float(silhouette_score(X_scaled, labels)), 6),
        "silhouette_evaluation": "all_customers",
        "cluster_sizes": cluster_sizes(labels),
        "held_out_folds": folds,
        "scored_held_out_folds": sum(fold["silhouette_score"] is not None for fold in folds),
    }

    customer["Cluster"] = labels
    joblib.dump(kmeans, args.output_dir / "kmeans_model.joblib")
    joblib.dump(scaler, args.output_dir / "scaler.joblib")
    customer.to_csv(args.output_dir / "KMeans_Customer_Segments.csv", index=False)
    (args.output_dir / "evaluation_metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )

    print("Saved:", args.output_dir / "kmeans_model.joblib")
    print("Saved:", args.output_dir / "scaler.joblib")
    print("Saved:", args.output_dir / "evaluation_metrics.json")
    print("Saved:", args.output_dir / "KMeans_Customer_Segments.csv")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
