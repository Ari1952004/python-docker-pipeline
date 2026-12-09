-- Table: weekly_site_summary
-- Grain: One row represents one site for one reporting week.

CREATE TABLE IF NOT EXISTS weekly_site_summary (
    week_start_date DATE NOT NULL,
    week_end_date DATE NOT NULL,
    site_id INTEGER,
    total_requests INTEGER,
    completed_requests INTEGER,
    open_requests INTEGER,
    backlog_count INTEGER,
    ageing_0_24_hours INTEGER,
    ageing_24_48_hours INTEGER,
    ageing_above_48_hours INTEGER
);
