# Cold start and demo fallback

Use a dedicated empty MySQL 8 database. No screen recording is bundled; the checklist asks the student to make one from a real successful run.

## Windows cold start

Extract the entire ZIP, including the sibling Mac launcher and SQL dump. In PowerShell, change to the extracted `reversal-desk` folder, then run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe start.py --check
powershell -ExecutionPolicy Bypass -File .\Start-Reversal-Desk.ps1
```

The launcher asks for existing MySQL connection settings and starts the import. If you prefer a private MySQL instance, set `MYSQLD_PATH` to the installed MySQL 8 server executable, leave `MYSQL_USER` unset, and run `.\.venv\Scripts\python.exe -u start.py` instead of the PowerShell launcher. Resolve every FAIL first; the private port check needs the binary, while existing-server settings are only confirmed by a real startup connection.

## macOS cold start

In Terminal, change to the extracted `reversal-desk` folder:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python start.py --check
.venv/bin/python -u start.py
```

Install MySQL Server 8 first, or set `MYSQLD_PATH` to its executable if it is not found. For an existing MySQL server, copy `.env.example` to `.env`, uncomment and fill in `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` and `MYSQL_DATABASE`. Use a dedicated empty database and an account allowed to create tables and triggers. This also works on Linux under a non-root account with permission to the project directory.

Alternatively, from the directory **beside** `reversal-desk`, run `bash Start-Reversal-Desk-on-Mac.command`. It prompts for the root database password when no server configuration exists and chooses a free web port; use the actual address printed by that launcher. The manual `start.py` path uses port 8765; for an occupied web port, use `.venv/bin/python start.py --port 8766` (Windows: `.\.venv\Scripts\python.exe start.py --port 8766`).

## Ten steps for the live demo

1. Show the real startup terminal and its printed localhost address. State that this is a no-login workspace.
2. Open Overview and point out invoice counts and the date range.
3. Open Triage and explain High, Medium and Low priorities from invoice evidence.
4. In Orders, select customer 12346 and show sale 541431 at 10:01 and cancellation C541433 at 10:17 on 18 January 2011.
5. Show the same stock code, opposite 74,215-unit quantities and £0.00 net retained.
6. Open View report, run the model, and explain that the cluster describes context, not proven fraud.
7. Select C541433 and save a before/through comparison. Reload and show its stored ID.
8. Create or open a review. Enter an optional Reviewer name and Role (recorded, not enforced); add a factual note and save a decision.
9. Reload history, show the recorded labels, then close with a disposition and archive on the demo database.
10. Open the ER diagram and execute the read-only Database tour and Saved comparisons queries to connect the UI to stored evidence.

## If MySQL will not start

Keep the exact error and `.runtime/mysql.log` if it exists. Use the printed next step, then show `demo/ER-diagram.png`, `demo/Database-tour.sql`, `demo/Saved-comparisons.sql`, the deck and `demo/Reversal-Desk.postman_collection.json`. Show saved query output or a screen recording only if you actually produced it beforehand; neither has been generated here. Static diagrams, SQL text and the collection demonstrate planned structure, not successful end-to-end execution.

Record in advance: a cold start, the customer 12346 invoice pair, report and comparison persistence after reload, reviewer labels and history, CSV import twice, rollback on an invalid row, and the database query results. Play the recording once before class.

## Questions you will be asked

**Why did the historical model have a two-customer cluster?** The original four-feature K-Means separates two extreme customer histories from the other 4,370. Its 0.999 silhouette reflects that imbalance and cannot establish useful review quality.

**How do you know this is fraud?** We do not: the source contains cancellations, without verified fraud labels or proof of intent. A rapid match prioritises cancellations for human review.

**Why not a supervised model?** A supervised fraud classifier needs reliable labelled outcomes that this dataset lacks. We show deterministic invoice evidence and use K-Means only as descriptive context.

## Prove it live

**Run the following only against a disposable database.** After import, the ledger triggers should reject these attempts:

```sql
UPDATE invoice_lines SET quantity=4 WHERE line_id=1;
DELETE FROM invoice_lines WHERE line_id=1;
```

See `demo/Database-tour.sql` for read-only queries showing receipts, keys and audit events. The legacy sessions/access-event tables are unused; reviewer labels do not activate them.
