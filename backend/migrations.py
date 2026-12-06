"""Upgrade existing desks in place and enforce evidence retention below the HTTP layer."""

import re

DISPOSITION = "ENUM('Benign mistake','Product issue','Abuse escalated') NULL"


def upgrade(cur):
    cur.execute(
        "SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE FROM information_schema.columns WHERE TABLE_SCHEMA=DATABASE()"
    )
    columns = {(t, c): dtype for t, c, dtype in cur.fetchall()}
    for table in (
        "reviews",
        "review_events",
        "review_note_revisions",
        "ml_reports",
        "pattern_comparisons",
    ):
        if (table, "analyst_id") not in columns:
            cur.execute(
                (
                    f"ALTER TABLE {table} ADD analyst_id INT UNSIGNED NULL, ADD "
                    f"FOREIGN KEY (analyst_id) REFERENCES workspace_users(user_id)"
                )
            )
        name = f"desk_actor_{table}"
        cur.execute(
            "SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema=DATABASE() AND trigger_name=%s",
            (name,),
        )
        if not cur.fetchone()[0]:
            cur.execute(
                f"CREATE TRIGGER {name} BEFORE INSERT ON {table} FOR EACH ROW SET NEW.analyst_id=@desk_actor_id"
            )
    cur.execute("""SELECT tc.CONSTRAINT_NAME, cc.CHECK_CLAUSE
           FROM information_schema.TABLE_CONSTRAINTS tc
           JOIN information_schema.CHECK_CONSTRAINTS cc
             USING (CONSTRAINT_SCHEMA, CONSTRAINT_NAME)
           WHERE tc.TABLE_SCHEMA=DATABASE() AND tc.TABLE_NAME='ml_reports'
             AND tc.CONSTRAINT_TYPE='CHECK'""")
    for name, clause in cur.fetchall():
        if re.sub(r"[`()\s]", "", clause).lower() == "cluster_labelin0,1":
            identifier = name.replace("`", "``")
            cur.execute(f"ALTER TABLE ml_reports DROP CHECK `{identifier}`")
    new_lifecycle = ("reviews", "open_since") not in columns
    additions = {
        "reviews": {
            "disposition": DISPOSITION,
            "open_seconds": "BIGINT UNSIGNED NOT NULL DEFAULT 0",
            "open_since": "DATETIME(6) NULL DEFAULT CURRENT_TIMESTAMP(6)",
            "closed_at": "DATETIME(6) NULL",
            "archived_at": "DATETIME(6) NULL",
            "archived_model": "JSON NULL",
            "return_details": "JSON NULL",
            "reviewer_name": "VARCHAR(80) NULL",
            "reviewer_role": "VARCHAR(32) NULL",
        },
        "review_events": {
            "disposition": DISPOSITION,
            "reviewer_name": "VARCHAR(80) NULL",
            "reviewer_role": "VARCHAR(32) NULL",
        },
    }
    for table, fields in additions.items():
        missing = [
            f"ADD COLUMN {field} {ddl}"
            for field, ddl in fields.items()
            if (table, field) not in columns
        ]
        if missing:
            cur.execute(f"ALTER TABLE {table} " + ", ".join(missing))
    if "Archived" not in columns[("review_events", "event_type")]:
        cur.execute(
            "ALTER TABLE review_events MODIFY event_type ENUM('Opened','Updated','Note added','Archived') NOT NULL"
        )
    if new_lifecycle:
        # Count only intervals spent open, including cases closed and reopened before this upgrade.
        cur.execute("SELECT review_id,created_at FROM reviews")
        for rid, created in cur.fetchall():
            since, closed, seconds = created, None, 0
            cur.execute(
                "SELECT status,recorded_at FROM review_events WHERE review_id=%s ORDER BY recorded_at,event_id",
                (rid,),
            )
            for status, at in cur.fetchall():
                if status == "Closed" and since is not None:
                    seconds += max(0, int((at - since).total_seconds()))
                    since, closed = None, at
                elif status != "Closed" and since is None:
                    since, closed = at, None
            cur.execute(
                "UPDATE reviews SET open_seconds=%s,open_since=%s,closed_at=%s WHERE review_id=%s",
                (seconds, since, closed, rid),
            )
    cur.execute("""SELECT TABLE_NAME,CONSTRAINT_NAME FROM information_schema.referential_constraints
                   WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME IN ('invoices','reviews')
                   AND REFERENCED_TABLE_NAME='customers' AND DELETE_RULE='CASCADE'""")
    for table, key in cur.fetchall():
        identifier = key.replace("`", "``")
        cur.execute(
            f"ALTER TABLE {table} DROP FOREIGN KEY `{identifier}`, ADD CONSTRAINT fk_{table}_retained_customer "
            "FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE RESTRICT"
        )
    cur.execute("SHOW INDEX FROM reviews WHERE Key_name='ix_review_archive'")
    if not cur.fetchall():
        cur.execute("CREATE INDEX ix_review_archive ON reviews (archived_at,status,priority)")


def seal_evidence(cur):
    """Seal the imported ledger after the import commits. Fresh imports use a fresh database."""
    cur.execute(
        "SELECT TRIGGER_NAME FROM information_schema.triggers WHERE TRIGGER_SCHEMA=DATABASE()"
    )
    existing = {r[0] for r in cur.fetchall()}
    # Install the upload-aware insert guard before retiring the original unconditional guard.
    for table in ("invoices", "invoice_lines"):
        name = f"desk_append_{table}"
        if name not in existing:
            cur.execute(f"""CREATE TRIGGER {name} BEFORE INSERT ON {table} FOR EACH ROW
                BEGIN IF COALESCE(@desk_importing,0) <> 1 THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Use the CSV import for new invoice evidence';
                END IF; END""")
        old_guard = f"desk_keep_{table}_insert"
        if old_guard in existing:
            cur.execute(f"DROP TRIGGER {old_guard}")
    guards = {
        "invoices": ("UPDATE", "DELETE"),
        "invoice_lines": ("UPDATE", "DELETE"),
        "reviews": ("DELETE",),
        "review_events": ("UPDATE", "DELETE"),
        "review_note_revisions": ("UPDATE", "DELETE"),
    }
    for table, actions in guards.items():
        for action in actions:
            name = f"desk_keep_{table}_{action.lower()}"
            if name not in existing:
                cur.execute(
                    f"CREATE TRIGGER {name} BEFORE {action} ON {table} FOR EACH ROW "
                    "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Protected Reversal Desk evidence or audit history'"
                )
    if "desk_keep_archived_case" not in existing:
        cur.execute("""CREATE TRIGGER desk_keep_archived_case BEFORE UPDATE ON reviews FOR EACH ROW
                       BEGIN IF OLD.archived_at IS NOT NULL THEN
                       SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Archived review is read-only';
                       END IF; END""")
