-- Table: fact_requests
-- Grain: One row represents one validated and deduplicated service request.

CREATE TABLE IF NOT EXISTS fact_requests (
    request_id INTEGER PRIMARY KEY,
    req_no VARCHAR NOT NULL,
    raised_on TIMESTAMP,
    completed_on TIMESTAMP,
    site_id INTEGER,
    category_id INTEGER,
    status VARCHAR,
    source VARCHAR,
    priority VARCHAR,
    response_hours DECIMAL(10,2),
    sla_target_hours DECIMAL(10,2),
    is_sla_breached BOOLEAN,
    penalty_amount DECIMAL(10,2)
);
