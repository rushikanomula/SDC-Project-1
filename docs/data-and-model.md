## What the supplied files establish

The original project supplied `train_model.py`, a FastAPI model service, two fitted joblib artifacts, a fitted customer export, evaluation metrics, and a Kaggle notebook. It contained no analyst interface, application database or saved public endpoint. The original model server and training program are preserved in `model/`. The pinned runtime is scikit-learn 1.9.1. The supplied scaler.joblib and kmeans_model.joblib load without version warnings under 1.9.1; the later behaviour.joblib has now been retrained under 1.9.1 from the bundled compressed CSV. All 4,372 original exported assignments and all feature values were unchanged; weights and metrics were identical except for the new artifact fingerprint.

| From the supplied retail files | Verified value |
| --- | --- |
| Raw transaction lines | 541,909 |
| Lines with an identified customer | 406,829 |
| Anonymous lines excluded by the training and app import | 135,080 |
| Identified customers | 4,372 |
| Sale invoices / sale lines | 18,536 / 397,924 |
| Cancellation invoices / cancellation lines | 3,654 / 8,905 |
| Activity window for identified customers | 1 Dec 2010 08:26 through 9 Dec 2011 12:50 |
| Invoices containing multiple lines | 18,795 |
| Invoices with more than one line timestamp | 31 |

The importer keeps repeated source rows, signed quantities, zero prices and individual line timestamps because the training pipeline used them. A profile displays the most recently recorded country. Eight supplied customers had records in more than one country. The compressed CSV contains the original supplied bytes.

The 2025 dates, 4,588 sales, 226 cancellations, one-unit example, £35.50 line and £106.50 retained value in the mockups are illustrative. The app queries MySQL for the displayed figures. Five **starter reviews** use real invoice evidence and an illustrative initial Pending status. Their review-opening dates reflect the import. They have no invented analyst notes, decisions or closure dispositions.

For customer **#12346**, invoice **541431** contains +74,215 units of stock code 23166 at £1.04, and **C541433** contains −74,215 units at the same price. They are dated 18 January 2011 at 10:01 and 10:17. The signed line amounts are **£77,183.60** and **−£77,183.60**, giving **£0.00 net retained** for this customer’s full recorded history.

The source records C-prefixed cancellation invoices and prices in pounds sterling. It contains no separate record of physical receipt of returned goods, payment settlement or the shopper’s intent. Dataset attribution is to Daqing Chen (2015), *Online Retail*, UCI Machine Learning Repository, DOI 10.24432/C5BW33, licensed under CC BY 4.0. [Dataset and licence](https://archive.ics.uci.edu/dataset/352/online%2Bretail)


## Model service

With `FASTAPI_ML_URL` empty, the app loads `model/scaler.joblib` and `model/kmeans_model.joblib`, transforms the ordered raw features once and runs the fitted estimator. Local reports record a fingerprint of both files. Training baselines are imported from the supplied fitted export. Their saved timestamp is the time of import.

To exercise the supplied model as its own HTTP service on Windows, run this from the project root in a second terminal.

```powershell
.\.venv\Scripts\python.exe -m uvicorn model.main:app --host 127.0.0.1 --port 8001
```

Set `FASTAPI_ML_URL=http://127.0.0.1:8001/predict` in `.env` and restart the web application. A hosted HTTPS base URL or full `/predict` endpoint also works. For the supplied Kaggle/ngrok workflow, upload `model/main.py`, the two joblib files and `evaluation_metrics.json` together as a Kaggle dataset. Attach it to `model/Kaggle_Deploy.ipynb`, provide `NGROK_AUTHTOKEN` through Kaggle Secrets, and run its cells. The notebook discovers the files and prints the temporary URL while the session is running.

To test in Postman, send `POST /predict` with JSON `{"Recency":325,"Frequency":2,"Monetary":77183.6,"ReturnQuantity":74215}`. The supplied service returns `predicted_cluster: 1` for those inputs. A partial request receives 422. If the hosted endpoint is unavailable, the default `MODEL_FALLBACK=local` uses the local artifacts and marks the saved model version as hosted unavailable. Set `MODEL_FALLBACK=none` to return 502 without saving; an invalid remote cluster always returns 502 without saving. The original remote contract omits a model version, which is recorded as unreported.


## Model files and origins

| File | Origin | Purpose |
| --- | --- | --- |
| `train_model.py`, `main.py`, `scaler.joblib`, `kmeans_model.joblib` | Supplied | Original four-feature K-Means model and API |
| `Kaggle_Deploy.ipynb`, `evaluation_metrics.json` | Supplied | Deployment notebook and original metrics |
| `behaviour.py`, `train_behaviour.py`, `behaviour.joblib`, `behaviour_customers.csv`, `behaviour_metrics.json`, `behaviour_weights.json` | Added later | Six-feature descriptive segmentation |

The bundled `data/Online Retail.csv.gz` does contain hyphenated dates (for example `01-12-2010 08:26`), contrary to the earlier report. A temporary copy of `train_behaviour.py` was run under 1.9.1 against that file; no data or training feature definitions were changed. All 4,372 predictions and exported assignments matched the incoming export, feature differences were zero, centroid weights were identical, ARI was 0.978418174582635 and the smallest segment contained 737 customers. Only `behaviour.joblib` and the version fingerprint in `behaviour_metrics.json` changed; original scaler and K-Means artifacts were not retrained.
