
from pathlib import Path
import json
import duckdb

PROJECT_DIR = Path(__file__).resolve().parent
DB_PATH = PROJECT_DIR / "database" / "analytics.duckdb"

def main():
    con = duckdb.connect(str(DB_PATH))

    original_record = {
        "REQ_NO": "",
        "RAISED_ON": "2026-12-01 10:30:00",
        "COMPLETED_ON": "",
        "CATEGORY": "Road Maintenance",
        "SITE": "Chennai",
        "STATUS": "Open",
        "SOURCE": "Mobile App",
        "RESIDENT": "Test Resident",
        "MOBILE": "9999999999",
        "FLAT": "A101",
        "PRIORITY": "P2"
    }

    try:
        con.execute("""
            INSERT INTO rejects (
                raw_id,
                req_no,
                source_filename,
                source_row_number,
                reason_code,
                reason_description,
                original_record
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [
            1001,
            None,
            "rejects_test.csv",
            2,
            "MISSING_REQ_NO",
            "Request number is missing",
            json.dumps(original_record)
        ])

        print("Sample rejected record inserted successfully!")

        result = con.execute("""
            SELECT
                reject_id,
                raw_id,
                req_no,
                source_filename,
                source_row_number,
                reason_code,
                reason_description,
                original_record
            FROM rejects
        """).fetchall()

        for row in result:
            print("\nRejected Record:")
            print(row)

    finally:
        con.close()

if __name__ == "__main__":
    main()
