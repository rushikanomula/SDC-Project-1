# Product Return & Cancellation Pattern Analysis — K-Means FastAPI

The project groups customers from the Online Retail dataset using K-Means with two clusters and robust scaling. Silhouette score is the sole evaluation metric.

| Configuration | Full-data silhouette | Cluster sizes |
| --- | ---: | ---: |
| Previous standard scaling | 0.968321 | 4,370 / 2 |
| Packaged robust scaling | **0.999188** | 4,370 / 2 |

The score uses all 4,372 customers, including the customers used to fit the model. The smaller cluster contains two customers with extreme return quantities. In a five-fold check, only two held-out folds received customers in both clusters. Silhouette is undefined for each of the three folds with one predicted cluster, so those scores appear as `null` in the metrics JSON. Silhouette measures cluster separation.

## Files

- `Online Retail.csv` — copy of the user-uploaded data (`Online Retail 3(1).csv`).
- `train_model.py` — preprocesses transactions, creates customer features, trains K-Means (K=2) with robust scaling, evaluates it by silhouette score, saves artifacts.
- `main.py` — FastAPI server, `/`, `/health`, `/predict` and `/metrics`.
- `kmeans_model.joblib`, `scaler.joblib` — already-trained artifacts (retraining is optional).
- `evaluation_metrics.json` — evaluation results for the saved model.
- `KMeans_Customer_Segments.csv` — fitted customer-level cluster assignments.
- `requirements.txt` — Python dependencies.
- `Kaggle_Deploy.ipynb` — launch a temporary public API from a Kaggle Notebook with an ngrok URL.

## Run locally (Windows/macOS/Linux)

Open a terminal in the `Product_Return_API` folder, then:

```bash
python -m pip install -r requirements.txt
python train_model.py
python -m uvicorn main:app --reload
```

Once you see `Uvicorn running on http://127.0.0.1:8000`, visit:

- Interactive API docs: <http://127.0.0.1:8000/docs>
- Health endpoint: <http://127.0.0.1:8000/health>
- Evaluation metrics: <http://127.0.0.1:8000/metrics>

You may skip `python train_model.py` if you are using the pretrained artifacts that came in the ZIP. Re-training regenerates the model, scaler, metrics and customer segments using the supplied dataset.

## Test with Postman (localhost)

Method: `POST`  
URL: `http://127.0.0.1:8000/predict`  
Body → raw → JSON:

```json
{
  "Recency": 30,
  "Frequency": 5,
  "Monetary": 1250.50,
  "ReturnQuantity": 2
}
```

An HTTP 200 response returns `predicted_cluster`, an integer from 0 or 1, and a short explanation. Actual cluster number depends on the trained model. These features are **already aggregated at customer level** — the endpoint does not accept raw transaction rows.

## Run in Kaggle and get a public URL

1. Create a **new Kaggle Dataset** containing `Product_Return_API_K2.zip`, or attach the ZIP as an input resource to a Kaggle Notebook.
2. Create a Kaggle Notebook; enable **Internet** access if available on your account. Upload `Kaggle_Deploy.ipynb` to Kaggle (or copy its cells into a notebook) and attach your ZIP dataset through **Add Input**.
3. Create a free account at <https://dashboard.ngrok.com/signup>. In the Kaggle Notebook, go to **Add-ons → Secrets**, add secret named `NGROK_AUTHTOKEN` containing your ngrok token, and grant the notebook access. **Never paste your token directly into a public notebook**.
4. Run the cells in `Kaggle_Deploy.ipynb` sequentially. The notebook discovers the attached ZIP, extracts the project, starts Uvicorn in the Kaggle session, and prints a temporary public HTTPS URL.
5. Copy the printed `https://...ngrok-free.app/predict` URL into Postman. Use the same JSON body as above and click **Send**.
6. Visit `https://...ngrok-free.app/docs` for the Swagger UI. Keep the Kaggle session running while testing.

**Limitations:** Kaggle is a notebook execution environment, **not an always-on API hosting platform**. The Kaggle/ngrok URL stops working once the kernel/server/tunnel is stopped, and public tunneling may be restricted by your Kaggle account or network settings. For permanent hosting, deploy FastAPI on a server-oriented service.

**Security:** This teaching/demo API is public while its tunnel runs; it does not authenticate callers. Do not attach private datasets, secrets, or personally identifying data to public API responses. `joblib.load()` uses pickle under the hood: only load artifacts you trust, and prefer compatible Python/scikit-learn versions.

