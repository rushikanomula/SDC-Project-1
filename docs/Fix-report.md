# Reversal Desk — Round 2 fix report

## 1. Summary

The workspace remains no-login and binds to localhost. A fresh development install now runs 40 unit tests successfully; Ruff and Black pass. Optional reviewer names and informational role labels are saved with review events. The deck and thirteen-table ER diagram agree, the README is shorter, and the rehearsal pack is ready. The behavior model was retrained under the pinned 1.9.1 runtime with every original customer assignment unchanged; live MySQL execution remains unverified.

## 2. Per task

| Task | Status | Files changed | Evidence |
| --- | --- | --- | --- |
| 1 Development install | Done | `requirements-dev.txt`, `requirements.txt`, `README.md`, `docs/verification.md` | Added `httpx>=0.27,<1`. A clean venv installed the final dev requirements and ran 40 unit tests with zero errors. Also pinned FastAPI 0.141.1 after the former range selected 0.165.1 and failed inside its telemetry API. |
| 2 Consistent numbers | Done | `demo/Reversal-Desk.pptx`, `demo/archive/Reversal-Desk-round2-before.pptx`, `docs/Fix-report.md`, `docs/verification.md` | Current deck and current documentation use 40 unit tests. Recomputed the source counts below. Fixed slide 6's erroneous fourteen-table statement to thirteen. Deck backup retains the incoming text intentionally. |
| 3 Title placeholders | Done | `docs/BEFORE-YOU-PRESENT.md` | Exact slide-1 text is listed in section 5 below and remains unchanged in the deck. |
| 4 Legacy tables | Done — retain branch | `schema.sql`, `docs/schema-review.md`, `README.md`, `demo/ER-diagram.svg`, `demo/ER-diagram.png`, deck slide 6 | Incoming review was incorrect: `reviews.detail` still joins `workspace_users`; five nullable attribution FKs depend on it. Retained all tables under the real-dependency branch. Labeled sessions/access events legacy and unused. No table, row or FK was dropped. SVG and embedded PNG contain the same thirteen table names as the schema. Reference inventory is in `docs/schema-review.md`. |
| 5 Stakeholder traceability | Done; live database unverified | `backend/reviews.py`, `backend/migrations.py`, `schema.sql`, `static/forms.js`, `static/review-workspace.js`, `static/reports.js`, `tests/test_reviewers.py`, `tests/test_escape.py`, README, demo guide, deck slide 3 | Existing `analyst_id` fields identify historical account IDs; current no-login inserts use a null actor. Added nullable `reviewer_name` and `reviewer_role` on reviews and events through additive idempotent migration. Tests cover trimming, 80-character limit, 422 on a 90-character name, opening/note/decision/archive snapshots, and migration twice. Node verifies the actual JS form/history escape names. No login or permission checks were added. |
| 6 README | Done | `README.md`, `docs/walkthrough.md`, `docs/verification.md` | Removed duplicate links, moved detailed walkthrough/methodology, kept the five clicks. README is 50 lines; launcher table starts at line 29. All relative Markdown links resolve. |
| 7 Style and model warning | Done | Python modules under `backend/`, `start.py`, `model/behaviour.joblib`, `model/behaviour_metrics.json`, `docs/data-and-model.md` | Existing Black/Ruff configs already specified 100. Wrapped long strings with AST equality checks, ran Black and Ruff, then all tests. No Python line in backend/app/start exceeds 120 characters. The bundled hyphenated-date CSV made retraining possible; all 4,372 original assignments and feature values matched exactly. Original scaler/K-Means artifacts are untouched. All three joblib files now load under 1.9.1 with version warnings promoted to errors. |
| 8 Cold-start pack | Done — student rehearsal pending | `docs/DEMO-FALLBACK.md`, `docs/BEFORE-YOU-PRESENT.md`, `demo/Audit-update.md` | Exact Windows/macOS commands, a ten-step live demonstration, fallback artifacts and a recording plan. Student checklist is unticked; no cold-start or recording is claimed. |

### Observed final commands

These were run from the project root using a second, newly created environment installed from the final `requirements-dev.txt`. The environment used Python 3.12.16, FastAPI 0.141.1, scikit-learn 1.9.1, httpx 0.29.0, Ruff 0.17.6 and Black 26.10.1. The source requirement ranges were otherwise retained.

```text
$ python -m unittest discover -s tests
<fresh-venv>/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
  from starlette.testclient import TestClient as TestClient  # noqa
........................................
----------------------------------------------------------------------
Ran 40 tests in 1.626s

OK
```

```text
$ ruff check .
All checks passed!
```

```text
$ black --check .
Skipping .ipynb files as Jupyter dependencies are not installed.
You can fix this by running ``pip install "black[jupyter]"``
All done! ✨ 🍰 ✨
32 files would be left unchanged.
```

```text
$ python start.py --check
PASS  Python 3.11 or later
PASS  fastapi
PASS  uvicorn
PASS  mysql.connector
PASS  sklearn
PASS  pandas
PASS  joblib
PASS  multipart
FAIL  MySQL server binary — Install MySQL Server 8 or set MYSQLD_PATH; alternatively configure MYSQL_USER for an existing server.
PASS  Private MySQL port 33317
PASS  Web port 8765
```

```text
$ python checks/verify_workflow.py
not run: no MySQL
```

There are zero test errors. A third-party Starlette/httpx deprecation warning remains; it does not concern the model version. Black explicitly skips notebooks without its optional Jupyter integration and passes its Python-file checks.

### Number checks and rendering

| Claim | Checked source | Result |
| --- | --- | --- |
| 406,829 identified lines; 4,372 customers | Streamed the bundled compressed CSV using the importer's identified-customer rule | Agree |
| 3,654 cancellation invoices; 1,589 cancelling customers | Distinct `(customer_id, InvoiceNo)` with C-prefix, and distinct cancelling customer IDs | Agree with slide 2 |
| 18,536 sale invoices; 541,909 raw rows | Same CSV scan | Agree with data document |
| Original 4,370 vs 2 split; 0.999188 silhouette | Supplied segment export and `evaluation_metrics.json` | Agree with slide 13; silhouette retained with caveat |
| 13 schema tables | `schema.sql` CREATE TABLE statements and SVG table headings | Incoming slide 6 said 14; corrected to 13 |
| Customer 12346: 74,215 units at £1.04; 10:01/10:17; £77,183.60 reversal, £0 net | Actual two source rows, 18 January 2011 | Agree with slide 9 and demo guide |
| 60-minute match and one-use closest earlier sale; two cancellations in 30 days | `backend/evidence.py`, existing boundary tests and new package tests | Agree with slide 8; rule unchanged |
| 40 unit tests | Fresh environment unittest discovery | Deck slide 11 and current docs agree |

LibreOffice exported the final 14-slide deck; rendered slides 3, 6 and 11 were visually inspected for clipping. Slide 6's inherited bullet styles were restored after inspection, keeping original geometry and fonts. The edited SVG was rendered to PNG and embedded in the deck. The exported PDF is included as `demo/Reversal-Desk-round2.pdf`. Slide 1 text is identical to the incoming deck.

## 3. Could not verify

- `python checks/verify_workflow.py`: **not run: no MySQL**. The preflight correctly prints FAIL for the missing server executable and exits with status 1; all other reported checks pass.
- First import, real schema migration twice, actual SQL persistence and reload, CSV deduplication/rollback, and ledger trigger execution require MySQL 8. Reviewer SQL and migration tests use mocks and do not establish a successful live database run.
- Windows/macOS launchers and cold starts on another computer or user account have not been run here. This host is Linux.
- No screen recording was produced, no initial-import time measured, and no student rehearsal performed. The supplied demo-prep PDF remains a historical file; use the updated deck and round-2 PDF for presenting.
- No browser keyboard rehearsal, Lighthouse or axe score is claimed. Node checks rendered HTML strings, not a complete browser session.

## 4. Decisions and assumptions

- The Round 2 instructions supersede the earlier sign-in prompt: no authentication, sessions, passwords, CSRF or permissions were reintroduced.
- The legacy-table retain branch applies because active review history still joins `workspace_users` and migration foreign keys target it. No destructive cleanup or empty-table drop was necessary; no data was dropped.
- Reviewer labels are optional, self-reported text. Omitted update fields retain the current label; explicitly empty fields clear it. Every new event snapshots the entered/current values, and the UI labels the role as recorded, not enforced. Older events keep their historical actor or show Not recorded.
- `model/train_behaviour.py` can read the bundled gzip CSV with its expected day-month-year format, contrary to the earlier report. Retraining ran in a temporary folder under 1.9.1 with fixed existing seeds and single-thread numerical libraries. All original predictions/exported assignments were unchanged, feature differences were zero, weights were identical, ARI was 0.978418174582635 and the smallest segment had 737 members. Only the behavior artifact and its fingerprint changed; no warning suppression was added.
- The FastAPI downgrade pin is necessary for a reproducible fresh install: the newly resolved 0.165.1 failed in telemetry with the installed OpenTelemetry API. The pinned older version passes the same tests. No scikit-learn pin, matching rule, ledger trigger behavior, original K-Means feature definition or supplied data changed.
- The ER SVG itself served as the editable source; its regenerated PNG is embedded in slide 6. All task boundaries have Git checkpoints in the working checkout; change patches accompany the package for review and rollback.

## 5. Left for the student

Fill in these exact lines on **slide 1**, which were deliberately left unchanged:

```text
Team: [Name 1] · [Name 2] · [Name 3] · [Name 4]
Roll numbers: [ ] · [ ] · [ ] · [ ]
Guide: [Faculty name]
```

Complete `docs/BEFORE-YOU-PRESENT.md`: cold start on another computer or fresh account; all preflight checks PASS; first-import timing; customer 12346 rehearsal; real reviewer history after reload; saved and checked fallback recording; charger, hotspot and project ZIP on USB; a final slide-1 check. These are pending actions, not completed work.

## 6. Expected rubric impact

- Presentation (5): consistent figures, unchanged team placeholders flagged, rendered edited slides and an honest model explanation; delivery still matters.
- Code Execution (20): reproducible development installation, 40 unit tests, lint/format checks and unchanged model assignments; live MySQL remains the main execution risk.
- Database Design (5): thirteen-table schema and diagram agree, legacy dependencies are explained, additive traceability fields are tested with mocks; demonstrate real constraints live.
- Stakeholder Usage (5): named reviewers and informational roles can be demonstrated in event history, without pretending to verify identity or enforce permissions.
- Innovation (5): preserves the explainable one-use evidence matcher and before/through replay; labels add traceability, not a new predictive claim. No marks are promised.
