# Audit update

The normal workspace opens without login or account roles. Local API changes require no session or CSRF token. Keep the server on localhost. The historical account implementation is inactive and preserved in `demo/archive/`; legacy attribution joins and foreign keys are retained; sessions and access events are unused.

Triage ranks customers with cancellations and no open review using explicit invoice evidence. Insights shows product, country and time hotspots. Reports save model context and comparison snapshots; the model is not a fraud classifier. The separate behavior artifact was saved under scikit-learn 1.8.0 and raises a version warning under the pinned 1.9.1 runtime.

Run `python -m unittest discover -s tests` for pure-logic checks. Run `python checks/verify_workflow.py` with MySQL 8 available for the isolated workflow. No public deployment of the behavior model is included.

Optional reviewer names and role labels are recorded for traceability, not enforced; they are self-reported and appear in event history.
