# Reversal Desk

Reversal Desk is a local workspace for examining e-commerce cancellations. It ranks possible sale-to-cancellation matches by explicit invoice rules, shows the saved evidence, and records human review decisions. K-Means adds customer context; the data has no verified fraud labels.

## Run it

Windows: extract the ZIP and run `powershell -ExecutionPolicy Bypass -File .\Start-Reversal-Desk.ps1` in the repository root.
macOS/Linux: from the repository root, run `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, then `.venv/bin/python -u start.py`.
Install MySQL Server 8 or configure an existing MySQL 8 database with the `MYSQL_*` values in `.env`. Run `python start.py --check` to check prerequisites before importing data. Then open http://127.0.0.1:8765/.

## Access

The local application has **no login, accounts, or role restrictions**. Anyone able to reach its localhost address can use its actions. Run it only on a trusted computer and do not expose port 8765 publicly. Legacy and unused: `workspace_sessions` and `access_events` have no running-app use. `workspace_users` remains required by historical attribution joins and foreign keys; it does not grant permissions. These tables are retained without dropping rows.

Reviewer names and role labels are recorded for traceability, not enforced. Each new review, note, decision and archive snapshots the entered labels; they are self-reported and do not verify identity. Names are optional, trimmed and limited to 80 characters.

## What to click

1. Open **Overview** to see recorded invoice activity and the attention list.
2. Open **Triage** to inspect the rule-ranked worklist.
3. Select customer **12346** in **Orders** and open the dated invoice lines.
4. Open **View report**, run the model and save the before/through comparison for C541433.
5. Open **Reviews** to add a note, decision and disposition, then reload the saved case.

## Setup notes

The Windows PowerShell launcher creates a virtual environment, installs packages, asks for MySQL connection settings and opens the browser. Initial import of 406,829 identified lines can take several minutes. An existing database account needs schema and trigger privileges. An empty `MYSQL_USER` allows the local private MySQL launcher to locate `mysqld`; `MYSQLD_PATH` can point to a custom location. The bundled macOS launcher sits in the repository root.

| File | OS | Purpose | When to use |
| --- | --- | --- | --- |
| `Start-Reversal-Desk.ps1` | Windows | Canonical launcher; hidden password prompt | Normal Windows demo |
| `Start Reversal Desk.cmd` | Windows | Alternate CMD launcher; password prompt is visible | If PowerShell is unavailable |
| `Start-Reversal-Desk-on-Mac.command` | macOS | Launcher with a free web port | macOS double-click demo |
| `Verify-on-Mac.command` | macOS | Isolated database workflow check | Before demo |
| `Verify-on-Windows.ps1` | Windows | Isolated database workflow check | Before demo |

Use `schema.sql` to initialize a new database.

See [Detailed walkthrough](docs/walkthrough.md) for screen actions, CSV import and the worked example.

## Documentation and checks

The current release uses the newly trained six-feature behaviour model. For model numbers and API examples, use the data and model notes below. The existing deck and PDFs describe earlier project versions.

- [Data and model](docs/data-and-model.md): source counts, feature definitions, artifact origins and hosted setup.
- [Verification](docs/verification.md): install `requirements-dev.txt`, run tests, lint and startup checks.
- [Demo fallback](docs/DEMO-FALLBACK.md): exact cold-start commands and a ten-step demo.
- [Before you present](docs/BEFORE-YOU-PRESENT.md): team placeholders and rehearsal checklist.
- [Fix report](docs/Fix-report.md): observed results and remaining limits.
- [Schema review](docs/schema-review.md): retained legacy tables and reference inventory.

Install development tools with `python -m pip install -r requirements-dev.txt`, then run `python -m unittest discover -s tests`.

Website update: Insights includes matching-window sensitivity and review handling time. Reviews supports filtered CSV export, and reports show local-fallback notices. See [Website update notes](docs/WEB-UPDATE.md) for the current website checks.
