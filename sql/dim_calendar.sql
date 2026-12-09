-- Table: dim_calendar
-- Grain: One row represents one calendar date.

CREATE TABLE IF NOT EXISTS dim_calendar (
    date_key INTEGER PRIMARY KEY,
    calendar_date DATE NOT NULL,
    year INTEGER,
    month INTEGER,
    month_name VARCHAR,
    week_number INTEGER,
    day_name VARCHAR
);
