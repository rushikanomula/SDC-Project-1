## What the supplied files establish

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


## Deployed model

Reversal Desk uses a newly fitted six-feature K-Means model to group observed customer histories by purchase and reversal behaviour. The source records transaction reversals. It has no verified fraud, warehouse return receipt or future-cancellation target. The groups support comparison with peers, while review decisions use individual invoice evidence.

| Model input | What it measures |
| --- | --- |
| `Recency` | Whole days from the customer's last observed line to the reference time. New reports use the latest dataset activity. Replay uses the selected invoice timestamp. |
| `Frequency` | Count of distinct invoice numbers, including cancellations. |
| `CancelledValueRate` | Absolute negative line value divided by positive line value. Returns `null` when there is no positive value. |
| `UnitReturnRate` | Absolute negative units divided by positive units. Returns `null` when there are no positive units. |
| `CancellationInvoiceRate` | C-prefixed cancellation invoices divided by the total number of invoices. |
| `RapidPairs` | Count of matched positive sale and negative cancellation lines for the same stock and absolute quantity within 60 minutes. A sale line can be used once. |

Both value and unit ratios can exceed 100% in partial histories. The fitted preprocessor fills missing ratios with training medians, applies `log1p`, standardizes each feature and clips standardized values to ±3. K-Means then assigns the nearest fitted centroid. Using ratios and clipping limits the influence of extreme transaction volumes. Gross sales, raw returned units and signed net value remain available as ledger totals.

### Evaluation

The training script holds out 875 customers before fitting and selecting the model. It compares three through eight clusters on the other 3,497 histories, requiring a smallest group of at least 2% of the training set and a mean adjusted Rand index of at least 0.80 across 10 bootstrap fits. Among eligible candidates, three clusters had the highest training silhouette. Their mean bootstrap ARI was **0.973**. The held-out silhouette was **0.417** and every cluster was represented, with 163, 239 and 473 customers. The holdout tests separation on other customers from the same historical dataset.

After evaluation, the release refits the selected configuration across all 4,372 customers. These are the deployed groups. Each characteristic is a group median.

| Segment | Customers | Invoices | Cancellation invoice share | Recency |
| --- | ---: | ---: | ---: | ---: |
| 0 · Higher cancellation share | 789 | 4 | 40% | 72 days |
| 1 · Low activity and few cancellations | 2,374 | 1 | 0% | 80 days |
| 2 · Recent, frequent activity | 1,209 | 8 | 13% | 8 days |

Silhouette runs from −1 to 1 and measures cohesion and separation. ARI measures agreement between sets of assignments, even when a fit changes the numbering. These metrics describe cluster structure. Within a cancellation replay, a segment can stay the same even when individual ledger measures change.

The older experiment in `model/legacy/` split customers 4,370 versus 2. Its silhouette of 0.999 reflected a tiny extreme group. It is retained for historical reproducibility. Reports from earlier versions keep their original evidence and model versions.

### Run or retrain

The desk uses the bundled weights by default. Run the optional matching model service from the project root.

```sh
python -m uvicorn model.main:app --host 127.0.0.1 --port 8001
```

Set `FASTAPI_ML_URL=http://127.0.0.1:8001/predict` in the web app environment to use that service. An unavailable configured service can fall back to the bundled weights with `MODEL_FALLBACK=local`. Set `MODEL_FALLBACK=none` to require the hosted service. Successful hosted responses must identify the matching model version and six-field contract. An older hosted service should be redeployed from this release.

Example JSON for `POST /predict` with both of customer 12346’s lines observed at 10:17.

```json
{"Recency":0,"Frequency":2,"CancelledValueRate":1,"UnitReturnRate":1,"CancellationInvoiceRate":0.5,"RapidPairs":1}
```

The fitted model returns segment 0 for these inputs. See `/docs` for field validation, `/health` for the fitted version and `/metrics` for evaluation. An updated Postman collection is in `demo/`, and `model/Kaggle_Deploy.ipynb` contains a temporary hosting workflow.

```sh
python -m pip install -r requirements-dev.txt
python -m model.train_behaviour "data/Online Retail.csv.gz"
```

Training writes `behaviour_weights.json`, `behaviour_metrics.json` and `behaviour_customers.csv`. Commit or deploy these three files together after a retrain. The website and optional inference server use NumPy and do not need scikit-learn installed at runtime.
