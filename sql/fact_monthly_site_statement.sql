-- Table: fact_monthly_site_statement
-- Grain: One row represents one site for one reporting month.

CREATE TABLE IF NOT EXISTS fact_monthly_site_statement (
    report_month DATE NOT NULL,
    site_id INTEGER,
    total_requests INTEGER,
    completed_requests INTEGER,
    open_requests INTEGER,
    breached_requests INTEGER,
    total_penalty DECIMAL(10,2),
    monthly_cap DECIMAL(10,2),
    final_penalty DECIMAL(10,2)
);
