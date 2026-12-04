-- MySQL 8.0.16+. Select an empty database before running this file.
-- An invoice is counted once even when it has many product lines or timestamps.
CREATE TABLE IF NOT EXISTS customers (
    customer_id INT UNSIGNED PRIMARY KEY,
    country VARCHAR(100) NULL,
    origin ENUM('Dataset','Analyst','Corrected') NOT NULL DEFAULT 'Analyst'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    customer_id INT UNSIGNED NOT NULL,
    invoice_no VARCHAR(32) NOT NULL,
    invoice_type ENUM('Sale','Cancellation') NOT NULL,
    invoice_date DATETIME NOT NULL,
    UNIQUE KEY uq_customer_invoice (customer_id,invoice_no),
    INDEX ix_invoice_date (invoice_date,invoice_type,customer_id),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS invoice_lines (
    line_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    invoice_id BIGINT UNSIGNED NOT NULL,
    stock_code VARCHAR(30) NOT NULL,
    product_name VARCHAR(255) NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(16,4) NOT NULL,
    occurred_at DATETIME NOT NULL,
    origin ENUM('Dataset','Analyst','Corrected') NOT NULL DEFAULT 'Analyst',
    INDEX ix_line_time (occurred_at),
    INDEX ix_invoice_lines (invoice_id,occurred_at),
    CHECK (quantity <> 0),
    CHECK (unit_price >= 0),
    FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS ml_reports (
    report_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    customer_id INT UNSIGNED NOT NULL,
    recency_days INT UNSIGNED NOT NULL,
    frequency INT UNSIGNED NOT NULL,
    monetary DECIMAL(20,4) NOT NULL,
    return_quantity BIGINT UNSIGNED NOT NULL,
    cluster_label TINYINT UNSIGNED NOT NULL,
    reference_at DATETIME NOT NULL,
    saved_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    model_version VARCHAR(100) NOT NULL,
    method ENUM('Training baseline','Local model','Hosted model') NOT NULL,
    evidence JSON NOT NULL,
    INDEX ix_report_customer_time (customer_id,saved_at,report_id),
    CHECK (cluster_label IN (0,1)),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reviews (
    review_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    customer_id INT UNSIGNED NOT NULL,
    priority ENUM('High','Medium','Low') NOT NULL,
    status ENUM('Pending','Investigating','Closed') NOT NULL DEFAULT 'Pending',
    decision ENUM('Needs follow-up','No action','Escalate') NULL,
    disposition ENUM('Benign mistake','Product issue','Abuse escalated') NULL,
    open_seconds BIGINT UNSIGNED NOT NULL DEFAULT 0,
    open_since DATETIME(6) NULL DEFAULT CURRENT_TIMESTAMP(6),
    closed_at DATETIME(6) NULL,
    archived_at DATETIME(6) NULL,
    archived_model JSON NULL,
    reason VARCHAR(500) NOT NULL,
    return_details JSON NULL,
    evidence JSON NOT NULL,
    reviewer_name VARCHAR(80) NULL,
    reviewer_role VARCHAR(32) NULL,
    origin ENUM('Starter case','Analyst') NOT NULL DEFAULT 'Analyst',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    INDEX ix_review_queue (status,priority,updated_at),
    INDEX ix_review_customer (customer_id,updated_at),
    INDEX ix_review_archive (archived_at,status,priority),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS review_events (
    event_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    review_id BIGINT UNSIGNED NOT NULL,
    event_type ENUM('Opened','Updated','Note added','Archived') NOT NULL,
    status ENUM('Pending','Investigating','Closed') NOT NULL,
    decision ENUM('Needs follow-up','No action','Escalate') NULL,
    disposition ENUM('Benign mistake','Product issue','Abuse escalated') NULL,
    note TEXT NULL,
    reviewer_name VARCHAR(80) NULL,
    reviewer_role VARCHAR(32) NULL,
    recorded_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    INDEX ix_events_review (review_id,recorded_at,event_id),
    FOREIGN KEY (review_id) REFERENCES reviews(review_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Corrections are append-only so the original text and every edit remain inspectable.
CREATE TABLE IF NOT EXISTS review_note_revisions (
    revision_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    event_id BIGINT UNSIGNED NOT NULL,
    change_type ENUM('Edited','Removed') NOT NULL,
    note TEXT NULL,
    changed_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    INDEX ix_note_changes (event_id,revision_id),
    FOREIGN KEY (event_id) REFERENCES review_events(event_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS data_imports (
    source_name VARCHAR(80) PRIMARY KEY,
    imported_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    source_rows INT UNSIGNED NOT NULL,
    imported_lines INT UNSIGNED NOT NULL,
    skipped_anonymous INT UNSIGNED NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS csv_uploads (
    upload_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    uploaded_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    source_rows INT UNSIGNED NOT NULL,
    added_lines INT UNSIGNED NOT NULL,
    added_invoices INT UNSIGNED NOT NULL,
    added_customers INT UNSIGNED NOT NULL,
    skipped_existing INT UNSIGNED NOT NULL,
    skipped_anonymous INT UNSIGNED NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS pattern_comparisons (
    comparison_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    customer_id INT UNSIGNED NOT NULL,
    result JSON NOT NULL,
    saved_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    INDEX ix_comparison_customer (customer_id,saved_at),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- Legacy attribution target; no authentication or permissions are active.
CREATE TABLE IF NOT EXISTS workspace_users (
    user_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(80) NOT NULL UNIQUE,
    password_hash CHAR(64) NOT NULL,
    salt CHAR(32) NOT NULL,
    role ENUM('Analyst','Supervisor') NOT NULL,
    failed_attempts INT UNSIGNED NOT NULL DEFAULT 0,
    locked_until DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- Legacy and unused by the running application. Retain any existing rows.
CREATE TABLE IF NOT EXISTS workspace_sessions (
    token_hash CHAR(64) PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    csrf VARCHAR(64) NOT NULL,
    expires_at DATETIME(6) NOT NULL,
    INDEX ix_session_expiry (expires_at),
    FOREIGN KEY (user_id) REFERENCES workspace_users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- Legacy and unused by the running application. Retain any existing rows.
CREATE TABLE IF NOT EXISTS access_events (
    event_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    actor_id INT UNSIGNED NULL,
    action VARCHAR(80) NOT NULL,
    username VARCHAR(80) NOT NULL,
    recorded_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    FOREIGN KEY (actor_id) REFERENCES workspace_users(user_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
