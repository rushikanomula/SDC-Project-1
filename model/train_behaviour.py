"""Usage: python -m model.train_behaviour data/"Online Retail.csv.gz" """

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.metrics import adjusted_rand_score, davies_bouldin_score, silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from .behaviour import FEATURES, profile
from .inference import fingerprint


def preprocessing():
    return make_pipeline(
        SimpleImputer(strategy="median"),
        FunctionTransformer(np.log1p),
        StandardScaler(),
        FunctionTransformer(np.clip, kw_args={"a_min": -3, "a_max": 3}),
    )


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
    train, held_out = train_test_split(x, test_size=0.2, random_state=42)
    prep = preprocessing().fit(train)
    z = prep.transform(train)
    sweep = []
    for k in range(3, 9):
        model = KMeans(k, n_init=10, random_state=42).fit(z)
        labels = model.labels_
        scores = []
        for seed in range(10):
            sample = train.sample(n=len(train), replace=True, random_state=seed)
            boot_prep = preprocessing().fit(sample)
            other = KMeans(k, n_init=5, random_state=seed).fit(boot_prep.transform(sample))
            scores.append(adjusted_rand_score(labels, other.predict(boot_prep.transform(train))))
        sweep.append(
            dict(
                k=k,
                smallest=int(np.bincount(labels).min()),
                silhouette=float(silhouette_score(z, labels)),
                DB=float(davies_bouldin_score(z, labels)),
                ARI=float(np.mean(scores)),
            )
        )
    eligible = [r for r in sweep if r["smallest"] >= 0.02 * len(z) and r["ARI"] >= 0.8]
    if not eligible:
        raise RuntimeError(f"No candidate passed the segment size and stability criteria: {sweep}")
    best = max(eligible, key=lambda r: r["silhouette"])
    held_z = prep.transform(held_out)
    held_labels = KMeans(best["k"], n_init=10, random_state=42).fit(z).predict(held_z)
    held_out_metrics = dict(
        customers=len(held_out),
        sizes=np.bincount(held_labels, minlength=best["k"]).tolist(),
        silhouette=(
            float(silhouette_score(held_z, held_labels))
            if 1 < len(np.unique(held_labels)) < len(held_labels)
            else None
        ),
    )

    prep = preprocessing().fit(x)
    all_z = prep.transform(x)
    model = KMeans(best["k"], n_init=10, random_state=42).fit(all_z)
    x["segment"] = model.labels_
    x.index.name = "CustomerID"
    x.to_csv(root / "behaviour_customers.csv")
    medians = x.groupby("segment")[FEATURES].median()
    profiles = medians.astype(object).where(medians.notna(), None).to_dict("index")
    names = {
        i: (
            f"{p['Frequency']:.0f} {'invoice' if p['Frequency'] == 1 else 'invoices'}"
            f" · {p['CancellationInvoiceRate']:.0%} cancellation share"
            f" · {p['Recency']:.0f} days since activity"
        )
        for i, p in profiles.items()
    }
    weights = dict(
        impute=prep[0].statistics_.tolist(),
        mean=prep[2].mean_.tolist(),
        scale=prep[2].scale_.tolist(),
        centres=model.cluster_centers_.tolist(),
    )
    raw_weights = json.dumps(weights).encode("utf-8")
    (root / "behaviour_weights.json").write_bytes(raw_weights)
    metrics = dict(
        version=fingerprint(raw_weights),
        features=FEATURES,
        customers=len(x),
        names=names,
        profiles=profiles,
        sizes=x.segment.value_counts().to_dict(),
        sweep=sweep,
        selected=best,
        selection_customers=len(train),
        held_out=held_out_metrics,
        refit_silhouette=float(silhouette_score(all_z, model.labels_)),
    )
    (root / "behaviour_metrics.json").write_text(
        json.dumps(metrics, indent=2, allow_nan=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {key: metrics[key] for key in ("version", "selected", "held_out", "sizes")}, indent=2
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
