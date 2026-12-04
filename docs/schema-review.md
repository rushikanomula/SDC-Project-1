# Legacy schema decision

The incoming review incorrectly said no backend module used the account tables. `backend/reviews.py:detail` joins `workspace_users` to show historical actors. `backend/migrations.py:upgrade` installs five nullable `analyst_id` foreign keys and attribution triggers; `backend/db.py:transaction` sets their session variable to the default null in this no-login build. No active code sets a signed-in actor.

Decision: retain all thirteen tables, under the real-dependency branch of Task 4. No table or row is dropped and no foreign key is removed. `workspace_sessions` and `access_events` are legacy and unused; `workspace_users` is the historical attribution target. New names and role labels are self-reported, separately stored text.

The incoming SVG already contained all thirteen tables; slide 6 incorrectly said fourteen. Updated SVG labels and regenerated the PNG from that SVG.

## Reference inventory before reviewer changes

This lists code and SQL references in the requested source areas before reviewer changes. Documentation references are discussed above; obsolete text from the previous report is not repeated. Archived access code is historical, never imported. File line numbers describe the incoming package.

```text
demo/Database-tour.sql:5:-- Legacy access_events may be empty: this build does not sign users in.
demo/Database-tour.sql:6:SELECT event_id, action, recorded_at FROM access_events ORDER BY event_id DESC LIMIT 5;

backend/migrations.py:18:        if (table, "analyst_id") not in columns:
backend/migrations.py:20:                f"ALTER TABLE {table} ADD analyst_id INT UNSIGNED NULL, ADD FOREIGN KEY (analyst_id) REFERENCES workspace_users(user_id)"
backend/migrations.py:29:                f"CREATE TRIGGER {name} BEFORE INSERT ON {table} FOR EACH ROW SET NEW.analyst_id=@desk_actor_id"


backend/db.py:13:actor_id = ContextVar("actor_id", default=None)
backend/db.py:66:        cur.execute("SET @desk_actor_id=%s", (actor_id.get(),))
backend/reviews.py:126:        "SELECT e.*,u.username AS actor FROM review_events e LEFT JOIN workspace_users u ON u.user_id=e.analyst_id WHERE review_id=%s ORDER BY recorded_at DESC,event_id DESC",
```
