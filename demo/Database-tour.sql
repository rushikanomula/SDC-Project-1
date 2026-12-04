-- Read-only database tour; run after a successful import and demonstration.
SELECT upload_id, filename, added_invoices, skipped_existing FROM csv_uploads ORDER BY upload_id DESC LIMIT 5;
SELECT source_name, source_rows, imported_lines FROM data_imports ORDER BY imported_at DESC LIMIT 5;
SELECT revision_id, event_id, change_type, changed_at FROM review_note_revisions ORDER BY revision_id DESC LIMIT 5;
-- Legacy access_events may be empty: this build does not sign users in.
SELECT event_id, action, recorded_at FROM access_events ORDER BY event_id DESC LIMIT 5;
SELECT l.line_id, i.invoice_no, c.customer_id FROM invoice_lines l JOIN invoices i ON l.invoice_id=i.invoice_id JOIN customers c ON i.customer_id=c.customer_id LIMIT 5;
SELECT r.review_id, e.event_type, e.recorded_at FROM reviews r JOIN review_events e ON e.review_id=r.review_id ORDER BY e.event_id DESC LIMIT 5;
