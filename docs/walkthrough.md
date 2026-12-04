## Walk through the application

| Analyst action | Result |
| --- | --- |
| Open Overview | The timeline filters sale invoices, C-prefixed cancellations and the activity chart. Open reviews and the four-item investigation queue span all dates. |
| Open Orders and choose customer 12346 | Selection opens dated invoice lines, a grouped bar chart and review-linked refund requests. A double-click on the selected row or the Close details button dismisses it. New, Edit and Delete sit above customer search. Deletion requires an unused profile. |
| Open View report and select Run model | FastAPI calculates features from the customer's complete invoice history and calls the configured K-Means predictor. A successful analysis adds a MySQL report. Choose View report in history to read the saved snapshot at the top of the page. |
| Open Reviews and choose New review | Choose a customer and evidence line to prefill supported order, product and purchase details. The analyst can override them and enter a reported return date, requested refund, condition or notes. Only review-entered amounts populate the customer refund panel. |
| Close a review | Save the status and disposition, then use Archive review below activity history. The archive retains the evidence and decision. |
| Import CSV beside Timeline | Drop a UTF-8 file or use the file picker. The receipt lists new invoices, lines, customers and skipped rows. A stored invoice for the same customer is skipped in full. An invalid identified row cancels the import. |
 
The optional **data/import-example.csv** contains two illustrative invoices for demonstration customer 71001. Import it on a demo database to add one sale and one cancellation. Upload the same file again to see both lines counted as existing. Its date is 8 December 2011. Use a timeline that includes that date. Select the customer in Orders and use View report to run the model on the imported history.

An upload uses the eight Online Retail columns in the example file and accepts up to 64 MiB. Use GBP unit prices and an ISO date such as 2011-12-08 09:00. Store one complete invoice per customer and invoice number, including all its lines. New headers and lines are appended in one transaction. Existing ledger rows are protected against edits and deletion. Each successful upload writes a receipt to the csv_uploads table. Loading invoices leaves saved reports intact. A later model run uses the updated ledger.


## How evidence and clustering work

The matching rule requires the **same customer, stock code and absolute quantity**, with a sale preceding a cancellation by at most 60 minutes. The closest eligible sale line is used once. A match indicates evidence to inspect. The database provides no field establishing which sale the customer intended to cancel.

| Rule-based priority | Trigger |
| --- | --- |
| High | A possible rapid sale/cancellation pair meets all matching criteria. |
| Medium | The selected cancellation belongs to a period with at least two distinct cancellation invoices in the preceding 30 days, without a rapid match for that line. |
| Low | An isolated cancellation or a manually opened review without cancellation evidence. |

The supplied K-Means model uses two clusters and a fitted RobustScaler. Every analysis uses the same definitions and feature order as `model/train_model.py`.

| Feature | Exact definition |
| --- | --- |
| `Recency` | Whole elapsed days from the customer’s latest valid transaction to the latest valid transaction timestamp across the stored population. |
| `Frequency` | Number of distinct invoice numbers for the customer, including cancellations. |
| `Monetary` | Sum of positive line amounts in sterling. Cancelled amounts do not reduce this model input. The signed sum appears separately as net retained. |
| `ReturnQuantity` | Absolute sum of negative line quantities in the customer history. |

The original training code drops rows missing the customer ID, timestamp, quantity or unit price before aggregation. In the supplied identified rows those three transaction fields are present. The app requires a valid history and returns a clear 422 response for an empty one. Missing country is allowed.

Training assigned 4,370 customers to cluster 0 (*Main group*) and 2 to cluster 1 (*Small group*). The full-data silhouette score was **0.999188**. In the five held-out folds, two supported a silhouette calculation (0.998208 and 0.998141). The other three had a single predicted cluster. Silhouette measures cluster separation. The supplied data has no fraud outcome labels for evaluating fraud precision or recall.

Cluster membership describes purchasing and cancellation patterns in the training population.

See [Data and model](data-and-model.md) for the local and optional hosted model setup.

## Database relationships

```mermaid
erDiagram
    CUSTOMERS ||--o{ INVOICES : has
    INVOICES ||--|{ INVOICE_LINES : contains
    CUSTOMERS ||--o{ ML_REPORTS : has
    CUSTOMERS ||--o{ REVIEWS : has
    REVIEWS ||--|{ REVIEW_EVENTS : records
    REVIEW_EVENTS ||--o{ REVIEW_NOTE_REVISIONS : retains
```

`data_imports` separately records import coverage and completion. Invoice numbers are unique per customer. An invoice header groups multiple product rows and each line keeps its own timestamp. Reports and reviews each store a copy of their supporting evidence. An archived review also retains the segment context it displayed at archive time. `schema.sql` defines the tables, keys, indexes and checks. `backend/migrations.py` upgrades older local databases and installs the evidence and audit-retention triggers.

See [Verification](verification.md) for module roles and the test commands.

## Cancellation comparison and instructor demo

From a customer report, select a cancellation invoice and time, then choose **Analyze and save comparison**. Both profiles use that timestamp. The first uses strictly earlier lines. The second adds the selected invoice's lines at that timestamp. Multi-time invoices offer one choice per recorded timestamp. An empty earlier history has no cluster. Reload to see the stored comparison, including its evidence and model identity. Open the adjacent review panel to record the decision.

See **demo/Demo-guide.md**, **demo/Reversal-Desk.pptx**, the Postman collection and **demo/Saved-comparisons.sql**.

## Development checks

Install `python -m pip install -r requirements-dev.txt`, then run `python -m unittest discover -s tests`.
