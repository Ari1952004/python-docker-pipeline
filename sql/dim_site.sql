-- Table: dim_site
-- Grain: One row represents one standardised site.

CREATE TABLE IF NOT EXISTS dim_site (
    site_id INTEGER PRIMARY KEY,
    site_name VARCHAR NOT NULL,
    site_alias VARCHAR,
    is_active BOOLEAN DEFAULT TRUE
);
