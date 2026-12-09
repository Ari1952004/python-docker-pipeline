-- Table: fact_daily_site_category
-- Grain: One row represents one reporting date, site and request category combination.

CREATE TABLE IF NOT EXISTS fact_daily_site_category (
    report_date DATE NOT NULL,
    site_id INTEGER,
    category_id INTEGER,
    total_requests INTEGER,
    completed_requests INTEGER,
    open_requests INTEGER,
    breached_requests INTEGER
);
