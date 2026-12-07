
import duckdb

from reject_store import process_record


def test_invalid_record_is_inserted_into_rejects():
    con = duckdb.connect(":memory:")

    try:
        con.execute("""
            CREATE SEQUENCE rejects_id_seq START 1;

            CREATE TABLE rejects (
                reject_id BIGINT PRIMARY KEY
                    DEFAULT nextval('rejects_id_seq'),
                raw_id BIGINT,
                req_no VARCHAR,
                source_filename VARCHAR NOT NULL,
                source_row_number INTEGER NOT NULL,
                reason_code VARCHAR NOT NULL,
                reason_description VARCHAR NOT NULL,
                original_record JSON NOT NULL,
                rejected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        record = {
            "REQ_NO": "",
            "RAISED_ON": "2026-12-01 10:30:00",
            "COMPLETED_ON": "",
            "CATEGORY": "Road Maintenance",
            "SITE": "Chennai",
            "STATUS": "Open",
            "SOURCE": "Mobile App"
        }

        reason = process_record(
            con,
            record,
            "integration_test.csv",
            2,
            raw_id=1001
        )

        assert reason == "MISSING_REQ_NO"

        result = con.execute("""
            SELECT
                reason_code,
                source_filename,
                source_row_number,
                original_record->>'REQ_NO'
            FROM rejects
        """).fetchone()

        assert result == (
            "MISSING_REQ_NO",
            "integration_test.csv",
            2,
            ""
        )

    finally:
        con.close()


def test_valid_record_is_not_inserted():
    con = duckdb.connect(":memory:")

    try:
        con.execute("""
            CREATE SEQUENCE rejects_id_seq START 1;

            CREATE TABLE rejects (
                reject_id BIGINT PRIMARY KEY
                    DEFAULT nextval('rejects_id_seq'),
                raw_id BIGINT,
                req_no VARCHAR,
                source_filename VARCHAR NOT NULL,
                source_row_number INTEGER NOT NULL,
                reason_code VARCHAR NOT NULL,
                reason_description VARCHAR NOT NULL,
                original_record JSON NOT NULL,
                rejected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        record = {
            "REQ_NO": "REQ002",
            "RAISED_ON": "2026-12-01 10:30:00",
            "COMPLETED_ON": "",
            "CATEGORY": "Road Maintenance",
            "SITE": "Chennai",
            "STATUS": "Open",
            "SOURCE": "Mobile App"
        }

        reason = process_record(
            con,
            record,
            "integration_test.csv",
            3
        )

        count = con.execute(
            "SELECT COUNT(*) FROM rejects"
        ).fetchone()[0]

        assert reason is None
        assert count == 0

    finally:
        con.close()
