# Website update

This update changes the web application and its API checks. It keeps the no-login workspace and recorded reviewer names/roles. Slides, supplied data, saved model artifacts and database schema were not changed.

## What changed

- Insights compares 15, 30, 60 and 120 minute matching windows. The selection highlights the comparison table; it does not change the review queue's 60-minute rule. Counts come from the current database, use one sale once, and count cancellations in the selected date range with earlier supporting sales allowed. Results are cached by database, range and the latest immutable ledger line ID.
- Insights shows median accumulated open time for currently closed reviews, grouped by priority and disposition. This includes archived closed cases and all review dates; invoice date filters do not apply to this clearly labeled card.
- Reviews exports all matching active/archived rows, honoring the current search, priority, status and sort. The UTF-8 CSV preserves punctuation and neutralizes spreadsheet formula prefixes in text fields.
- Saved reports and comparisons visibly disclose when a hosted prediction failed and local inference was used. The notice survives reload because it reads the stored version marker.
- A four-feature cluster ID no longer determines the return-activity badge. Labels use recorded unit-return and cancellation-invoice ratios, with thresholds stated in the UI. Historical rows use their saved ratios, not current live totals. Clusters remain descriptive context, not a fraud verdict.
- Cancellation-comparison POST requests now accept a validated JSON body with `invoice` and `at`. The browser, HTTP workflow check and Postman requests were updated together. Recorded timestamps have no timezone offset.
- The Insights country table fits its desktop card, new controls work at mobile width, and the heatmap exposes numeric counts to screen readers.

## Verified

A disposable MySQL Community Server 8.0.46 was used on Linux. The complete dataset imported 406,829 lines, 4,372 customers and 4,372 baseline reports. Migration ran twice without errors. The execution host blocks Unix sockets, so the QA launcher selected loopback TCP with the same isolated data-directory and port assertions; no application startup policy was changed. This is a local execution check, not a rehearsal on a student's Windows/macOS laptop.

With MySQL tests enabled, the final suite reported:

```text
Ran 59 tests in 13.497s

OK
```

The normal command `python -m unittest discover -s tests` runs 58 non-database tests and skips the one opt-in MySQL test. All pass. Enable the disposable database suite with `RD_TEST_DB=isolated` and an installed MySQL 8 `mysqld` executable available through PATH or `MYSQLD_PATH`.

On Windows PowerShell:

```powershell
$env:RD_TEST_DB = "isolated"
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

On macOS/Linux:

```sh
RD_TEST_DB=isolated .venv/bin/python -m unittest discover -s tests
```

The MySQL test creates and removes its own instance; it never seeds an existing user database. It exercises CSV import twice, invalid-upload rollback, stale edits, archived-row protection, saved comparisons, the new Insights APIs, CSV export and migration twice.

A headless Chromium browser exercised the real running app and full dataset: Overview, Orders, Triage, Insights, recorded reviewer creation, a filtered CSV download, decision save and history reload, handling-time display, comparison JSON/save, local fallback persistence, and a 390-pixel mobile layout. No page JavaScript errors or page-level horizontal overflow were observed. The test database, including its illustrative reviewer, was removed; no demo actions are written into the delivered application.

Ruff, Black and the startup checklist passed. A third-party Starlette/httpx deprecation warning remains; it is not a test error. Black checks the Python files and skips the unchanged notebook without optional Jupyter support.

## Source counts displayed in Insights

| Window | Suggested pairs | Customers |
| --- | --- | --- |
| 15 minutes | 342 | 109 |
| 30 minutes | 447 | 123 |
| 60 minutes (unchanged default) | 472 | 130 |
| 120 minutes | 534 | 135 |

These counts describe the bundled dataset before any additional user imports. They are not accuracy, fraud labels or evidence of intent.

Logs: [MySQL tests](website-checks/mysql-tests.log), [browser smoke checks](website-checks/browser-smoke.log), [startup checklist](website-checks/preflight.log), [unit tests](website-checks/unit-tests.log), [Ruff](website-checks/ruff.log), and [Black](website-checks/black.log). Earlier reports/decks are retained as supplied; this note records the website update's checks. No screen recording or different-computer cold start is claimed.
