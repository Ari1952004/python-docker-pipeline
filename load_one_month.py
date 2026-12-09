"""
Load a single monthly file into DuckDB.

Usage:
    python load_one_month.py <path-to-monthly-file.csv>

What it does (all in one command):
  1. Reads one monthly CSV/Word file.
  2. Validates every record; accepted rows load into the monthly_data table,
     rejected rows go to the rejects table.
  3. Inserts exactly one row into the DuckDB run_log table showing
     rows_read, rows_loaded and rows_set_aside for that file.
  4. Enforces the invariant: rows_read = rows_loaded + rows_set_aside.

Existing files are not modified. This module only reads from
reject_store.py, reject_validator.py and sql/schema.sql.
"""

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from load_data import read_monthly_docx
from reject_store import process_record

PROJECT_DIR = Path(__file__).resolve().parent
DATABASE_DIR = PROJECT_DIR / "database"
DB_PATH = DATABASE_DIR / "analytics.duckdb"
SCHEMA_PATH = PROJECT_DIR / "sql" / "schema.sql"

TABLE_NAME = "monthly_data"
RUN_LOG_TABLE = "run_log"
EXPECTED_COLUMNS = [
    "REQ_NO",
    "RAISED_ON",
    "COMPLETED_ON",
    "CATEGORY",
    "SITE",
    "STATUS",
    "SOURCE",
    "RESIDENT",
    "MOBILE",
    "FLAT",
    "PRIORITY",
]

MONTHLY_CSV_PATTERN = re.compile(
    r"^AEFS_requests_(\d{4})_(\d{2})\.csv$",
    re.IGNORECASE,
)
MONTHLY_DOCX_PATTERN = re.compile(r"^(\d+)\s*month\b", re.IGNORECASE)


def quote_identifier(identifier):
    """Safely quote a DuckDB identifier."""
    return '"' + identifier.replace('"', '""') + '"'


def initialize_tables(con):
    """Create run_log table and ensure monthly_data and rejects exist."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8-sig")
    con.execute(schema_sql)

    con.execute(f"""
        CREATE SEQUENCE IF NOT EXISTS run_log_id_seq START 1;

        CREATE TABLE IF NOT EXISTS {quote_identifier(RUN_LOG_TABLE)} (
            run_id BIGINT PRIMARY KEY DEFAULT nextval('run_log_id_seq'),
            run_timestamp_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            source_file VARCHAR NOT NULL,
            rows_read INTEGER NOT NULL,
            rows_loaded INTEGER NOT NULL,
            rows_set_aside INTEGER NOT NULL,
            status VARCHAR NOT NULL,
            message VARCHAR,
            CHECK (rows_read = rows_loaded + rows_set_aside)
        );
    """)


def read_source_file(source_path):
    """Read a monthly CSV or Word file into a dataframe of EXPECTED_COLUMNS."""
    source_name = source_path.name

    if source_path.suffix.casefold() == ".docx":
        if not MONTHLY_DOCX_PATTERN.match(source_path.stem):
            raise ValueError(
                f"Word file name does not start with a month number: {source_name}"
            )
        df = read_monthly_docx(source_path)
    else:
        df = pd.read_csv(source_path, dtype=str, keep_default_na=False)

    if "source_file" in df.columns:
        raise ValueError(
            "The input data already contains a 'source_file' column. "
            "Rename or remove it; this column is added by the loader."
        )

    missing = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    return df[EXPECTED_COLUMNS].copy()


def write_run_log_row(con, source_file, rows_read, rows_loaded, rows_set_aside, status, message=""):
    """Insert one result row into the DuckDB run_log table."""
    con.execute(
        f"""
        INSERT INTO {quote_identifier(RUN_LOG_TABLE)} (
            source_file,
            rows_read,
            rows_loaded,
            rows_set_aside,
            status,
            message
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [source_file, rows_read, rows_loaded, rows_set_aside, status, message],
    )


def load_one_month(con, source_path):
    """Load one monthly file and record it in run_log.

    Returns (rows_read, rows_loaded, rows_set_aside).
    """
    source_name = source_path.name

    df = read_source_file(source_path)
    rows_read = len(df)
    original_records = df.to_dict(orient="records")

    expected_columns = EXPECTED_COLUMNS + ["source_file"]

    con.register("incoming_month", df.assign(source_file=source_name))
    try:
        con.execute(f"""
            CREATE TABLE IF NOT EXISTS {quote_identifier(TABLE_NAME)} AS
            SELECT * FROM incoming_month WHERE 1 = 0
        """)

        target_columns = [
            row[1] for row in con.execute(
                f"PRAGMA table_info({quote_identifier(TABLE_NAME)})"
            ).fetchall()
        ]
        if target_columns != expected_columns:
            raise ValueError(
                "Input schema does not match the existing DuckDB table. "
                f"Expected: {expected_columns}; received: {target_columns}"
            )

        con.execute("BEGIN TRANSACTION")
        try:
            # Idempotent replace: remove prior accepted + rejected rows for this source.
            con.execute(
                f"DELETE FROM {quote_identifier(TABLE_NAME)} "
                f"WHERE source_file = ?",
                [source_name],
            )
            con.execute(
                "DELETE FROM rejects WHERE source_filename = ?",
                [source_name],
            )

            accepted_rows = []
            rows_set_aside = 0
            for row_number, record in enumerate(original_records, start=2):
                reason_code = process_record(
                    con,
                    record,
                    source_name,
                    row_number,
                )
                if reason_code is None:
                    accepted_record = dict(record)
                    accepted_record["source_file"] = source_name
                    accepted_rows.append(accepted_record)
                else:
                    rows_set_aside += 1

            accepted_df = pd.DataFrame(accepted_rows, columns=expected_columns)
            con.register("accepted_month", accepted_df)
            try:
                con.execute(
                    f"INSERT INTO {quote_identifier(TABLE_NAME)} "
                    f"SELECT * FROM accepted_month"
                )
            finally:
                con.unregister("accepted_month")

            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise

    finally:
        con.unregister("incoming_month")

    rows_loaded = len(accepted_rows)

    if rows_read != rows_loaded + rows_set_aside:
        raise AssertionError(
            f"Row-count invariant violated for {source_name}: "
            f"rows_read={rows_read}, rows_loaded={rows_loaded}, "
            f"rows_set_aside={rows_set_aside}. "
            "Expected rows_read = rows_loaded + rows_set_aside."
        )

    write_run_log_row(
        con,
        source_name,
        rows_read,
        rows_loaded,
        rows_set_aside,
        "SUCCESS",
        "Loaded/replaced successfully",
    )

    return rows_read, rows_loaded, rows_set_aside


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Load one monthly file into DuckDB and record it in run_log."
    )
    parser.add_argument(
        "file",
        help=r"C:\Users\Nitin Pawar\Desktop\python-docker-pipeline\data\AEFS_requests_2025_11.csv",
    )
    args = parser.parse_args(argv)

    source_path = Path(args.file)
    if not source_path.is_file():
        print(f"File not found: {source_path}")
        return 1

    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(DB_PATH))
    try:
        initialize_tables(con)
        rows_read, rows_loaded, rows_set_aside = load_one_month(con, source_path)

        print(f"Loaded: {source_path.name}")
        print(f"  rows_read:     {rows_read:,}")
        print(f"  rows_loaded:   {rows_loaded:,}")
        print(f"  rows_set_aside: {rows_set_aside:,}")
        print(f"  invariant OK:  {rows_read} == {rows_loaded} + {rows_set_aside}")
        print(f"DuckDB database: {DB_PATH}")
        return 0
    except Exception as exc:
        # Record the failed attempt with zeros so the invariant still holds.
        try:
            write_run_log_row(
                con,
                source_path.name,
                0, 0, 0,
                "FAILED",
                str(exc),
            )
        except Exception:
            pass
        print(f"FAILED — {exc}")
        return 2
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
