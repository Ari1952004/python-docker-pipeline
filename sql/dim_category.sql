
-- Table: dim_category
-- Grain: One row represents one distinct standardised request category.

CREATE TABLE IF NOT EXISTS dim_category (
    category_id INTEGER PRIMARY KEY,
    category_name VARCHAR NOT NULL,
    category_alias VARCHAR,
    reporting_priority VARCHAR,
    is_excluded BOOLEAN DEFAULT FALSE
);