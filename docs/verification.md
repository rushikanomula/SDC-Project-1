# Verification

## Reproduce the development checks

From the `reversal-desk` directory, create and activate a fresh Python 3.11+ virtual environment. Use `.venv\Scripts\Activate.ps1` in Windows PowerShell, or `source .venv/bin/activate` in macOS/Linux after creating it with `python3 -m venv .venv` (Windows: `py -m venv .venv`). Then run:

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests
ruff check .
black --check .
python start.py --check
```

The development requirements explicitly include `httpx>=0.27,<1` for TestClient. FastAPI is pinned to 0.141.1: a fresh resolution of the former broad range selected 0.165.1, whose telemetry called `get_logger` with positional arguments rejected by its installed OpenTelemetry API. The pin is a downgrade to a working version, not a new framework or dependency upgrade. The final verification used another clean environment installed from the final requirement files, with Python 3.12.16 and scikit-learn 1.9.1.

## Historical verification for the earlier release

The following output predates the replacement model. Current model results are in [Data and model](data-and-model.md).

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

The 40 unit tests pass without a running database. They cover evidence rules, uploads, hosted/local predictions, exact exported assignments, no-login routes, escaping, reviewer validation and event-insert snapshots, and running the additive migration twice against a metadata mock. The event and migration tests do not replace an actual MySQL integration test. The TestClient dependency emits one third-party Starlette deprecation warning for httpx; there are zero errors and no scikit-learn version warnings. Black checks Python files; it explicitly skips notebooks because its optional Jupyter integration is not installed.

## Additional observed checks

- Data counts were recomputed directly from the bundled compressed CSV: 541,909 raw rows; 406,829 identified lines; 4,372 customers; 3,654 cancellation invoices; 1,589 customers with cancellations; 18,536 sale invoices. The supplied segment export has 4,370/2 assignments. Slide 6's incoming fourteen-table claim was incorrect; the schema defines thirteen tables and the SVG includes those same thirteen names.
- The temporary retraining run read the bundled hyphenated-date CSV under 1.9.1. All 4,372 original assignments and feature values were unchanged, weights were identical, ARI was 0.978418174582635 and the smallest segment had 737 customers. Only the behavior pickle and its version fingerprint changed. No warning filter hides version problems.
- Reviewer names longer than 80 trimmed characters return 422 before any database access. Opening, note, decision and archive inserts snapshot the labels in mocked database tests. Node executes the actual JS modules to check escaped names in both forms and history.
- All relative Markdown links in the README and docs resolve. README contains 50 lines, with the launcher table beginning before line 40.
- LibreOffice exported the final 14-slide deck to PDF. Slides 3, 6 and 11 were rendered and visually inspected; text remains within its boxes. Slide 1 retains the exact supplied placeholders. The updated ER PNG was regenerated from the edited SVG and embedded in slide 6.
- Long Python strings were wrapped using implicit adjacent literals. The transformation checked Python AST equality before saving, preserving SQL text and behavior. No Python line in backend, app.py or start.py exceeds 120 characters. Ruff and Black pass afterward.

## Not verified here

`python checks/verify_workflow.py`: **not run: no MySQL**. Live schema upgrades, first import, database persistence after browser reload, CSV deduplication/rollback, actual reviewer history reads, and ledger-trigger rejection require MySQL 8. Windows and macOS launchers, a cold start on another computer, and screen recording have not been performed. No browser keyboard rehearsal, Lighthouse or axe score is claimed.

## Schema evidence

There are thirteen canonical schema tables. Ten serve the workspace and import history; `workspace_users` is still joined by `backend/reviews.py:detail` for historical attribution and is targeted by five migration-installed nullable `analyst_id` foreign keys. `workspace_sessions` and `access_events` are legacy and unused by the running application. All three are retained under the prompt's real-dependency branch; no rows, tables or foreign keys are dropped. Names and role labels are separate self-reported fields and confer no permission. See [Schema review](schema-review.md).

The sibling `Reversal-Desk-Database.sql` remains an older populated dump with eight table definitions, different historical columns and triggers. It is not the canonical schema and must not be loaded over a live database. See [Data and model](data-and-model.md) and [Before you present](BEFORE-YOU-PRESENT.md).
