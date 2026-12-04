"""Usage: python model/train_behaviour.py path/to/retail.csv"""

import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from behaviour import FEATURES, profile
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.metrics import adjusted_rand_score, davies_bouldin_score, silhouette_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler


def main(source):
    root = Path(__file__).parent
    df = pd.read_csv(
        source, encoding="utf-8-sig", dtype={"InvoiceNo": str, "StockCode": str}
    ).rename(
        columns=dict(
            InvoiceNo="invoice",
            Quantity="qty",
            UnitPrice="price",
            InvoiceDate="time",
            StockCode="stock",
        )
    )
    df = df.dropna(subset=["CustomerID", "qty", "price", "time", "invoice"]).copy()
    df["time"] = pd.to_datetime(df.time, format="%d-%m-%Y %H:%M")
    df["cancel"] = df.invoice.str.startswith("C")
    df["line"] = df.index
    reference = df.time.max()
    customers = {int(cid): profile(lines, reference) for cid, lines in df.groupby("CustomerID")}
    x = pd.DataFrame.from_dict(customers, orient="index", columns=FEATURES)
    prep = make_pipeline(
        SimpleImputer(strategy="median"),
        FunctionTransformer(np.log1p),
        StandardScaler(),
        FunctionTransformer(np.clip, kw_args={"a_min": -3, "a_max": 3}),
    )
    z = prep.fit_transform(x)
    sweep = []
    models = {}
    for k in range(3, 9):
        model = KMeans(k, n_init=10, random_state=42).fit(z)
        labels = model.labels_
        scores = []
        for seed in range(10):
            sample = np.random.default_rng(seed).choice(len(z), len(z), replace=True)
            other = KMeans(k, n_init=5, random_state=seed).fit(z[sample])
            scores.append(adjusted_rand_score(labels, other.predict(z)))
        sweep.append(
            dict(
                k=k,
                smallest=int(np.bincount(labels).min()),
                silhouette=float(silhouette_score(z, labels)),
                DB=float(davies_bouldin_score(z, labels)),
                ARI=float(np.mean(scores)),
            )
        )
        models[k] = model
    eligible = [r for r in sweep if r["smallest"] >= 0.02 * len(z) and r["ARI"] >= 0.8]
    if not eligible:
        raise RuntimeError(str(sweep))
    best = max(eligible, key=lambda r: r["silhouette"])
    model = models[best["k"]]
    x["segment"] = model.labels_
    x.index.name = "CustomerID"
    x.to_csv(root / "behaviour_customers.csv")
    profiles = x.groupby("segment")[FEATURES].median().to_dict("index")
    names = {
        i: f"{p['Frequency']:.0f} invoices · {p['CancellationInvoiceRate']:.0%} cancellation share · {p['Recency']:.0f} days since activity"
        for i, p in profiles.items()
    }
    out = root / "behaviour.joblib"
    joblib.dump((prep, model), out)
    metrics = dict(
        version=hashlib.sha256(out.read_bytes()).hexdigest()[:16],
        features=FEATURES,
        customers=len(x),
        names=names,
        profiles=profiles,
        sizes=x.segment.value_counts().to_dict(),
        sweep=sweep,
        selected=best,
    )
    (root / "behaviour_metrics.json").write_text(json.dumps(metrics, indent=2))
    weights = dict(
        impute=prep[0].statistics_.tolist(),
        mean=prep[2].mean_.tolist(),
        scale=prep[2].scale_.tolist(),
        centres=model.cluster_centers_.tolist(),
    )
    (root / "behaviour_weights.json").write_text(json.dumps(weights))
    print(best, flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
