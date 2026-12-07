CREATE SEQUENCE IF NOT EXISTS rejects_id_seq START 1;

CREATE TABLE IF NOT EXISTS rejects (
    reject_id BIGINT PRIMARY KEY DEFAULT nextval('rejects_id_seq'),
    raw_id BIGINT,
    req_no VARCHAR,
    source_filename VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    reason_code VARCHAR NOT NULL,
    reason_description VARCHAR NOT NULL,
    original_record JSON NOT NULL,
    rejected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CHECK (reason_code IN (
        'MISSING_REQ_NO',
        'INVALID_RAISED_ON',
        'INVALID_COMPLETED_ON',
        'COMPLETED_BEFORE_RAISED',
        'DUPLICATE_REQUEST',
        'TEST_RECORD',
        'EXCLUDED_CATEGORY',
        'UNKNOWN_CATEGORY'
    ))
);
