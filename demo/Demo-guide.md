# Reversal Desk instructor demonstration

## Before class

Extract the entire archive. On Windows, install the Python and MySQL 8 prerequisites in README.md, then open Start Reversal Desk.cmd. Allow the first import to finish. Open http://127.0.0.1:8765. Use a disposable demo database for rehearsal. Leave FASTAPI_ML_URL empty for local inference. Run .venv\\Scripts\\python.exe checks\\verify_workflow.py from the project directory for the isolated MySQL workflow check. Confirm the agreed problem statement, names of four team members and submitted URL with the instructor. The earlier guide gives November 21 without a year.

## Recorded traceability

Enter an optional Reviewer name (up to 80 characters) and select Analyst, Review lead or Store operations. Names and roles are recorded for traceability, not enforced; they are self-reported labels, not authenticated identities. Each opening, note, decision and archive stores a snapshot, visible in the history. Older events retain their earlier actor or show Not recorded.

## Four speakers, one case

1. Open Reviews and RD-001. “Our analyst needs to decide whether a recorded cancellation deserves follow-up. The queue uses explicit invoice rules. A possible match requires the same customer, stock code and absolute quantity within 60 minutes.” Trace review-workspace.js → GET /api/reviews/{rid} → backend/reviews.py → reviews and review_events → inspector.
2. Open customer 12346’s report. Select C541433 under Return pattern comparison and press Analyze and save comparison. “Sale 541431 occurred at 10:01. Sixteen minutes later C541433 reversed 74,215 units. Both profiles use 10:17. Positive purchases stay at £77,183.60 because the cancellation does not subtract from that feature. Signed net value is £0.” Trace comparison.js → POST comparisons → invoice_lines and invoices → RobustScaler and K-Means → pattern_comparisons → result table.
3. Reload the page. Match the saved ID in the table to demo/Saved-comparisons.sql in the app's MySQL database. “This is the stored input, model identity, evidence and result from that run.” Trace report load → GET comparisons → pattern_comparisons → resultTable. Explain the ER slide or open ER-diagram.svg. For a live edit, change the Change heading to “Through minus before” in static/comparison.js. Hard refresh and show the same saved ID and inputs.
4. Enter your Reviewer name and Role (recorded, not enforced), add a factual note, choose a decision in Reviews and save. Close with a disposition on the demo database. Reload the review. “The analyst owns the decision. These invoices establish neither intent, settlement nor physical receipt.” Trace note click → POST review notes → review_events → activity history. Import the Postman collection and run it. Hosted model requests use model_url; local app requests use app_url. The local POST saves a comparison.

## Rubric evidence and limits

Presentation (5): use the deck, architecture slide and live case. Code execution (20): show a real launch, each request trace, local inference, valid replay and rejected sale selection. Database design (5): demonstrate keys, one-to-many relationships and stored evidence; create, read, edit and delete an unused customer in Orders. Stakeholder usage (5): complete the review and try the form controls with the keyboard. Innovation (5): explain how a change in cluster can direct attention to source invoices. A future study could compare replay results across more customers and measure analyst review time.

The 0.999188 silhouette reflects an extreme split across 4,372 customers, not useful fraud discrimination. Only two of five held-out folds could be scored. Cluster 1 contained two customers. There are no verified fraud outcomes for measuring fraud precision or recall.
