"""
12-Month Data to DuckDB Loader
--------------------------------
Reads monthly CSV files in data/raw/ and monthly Word tables in this folder,
or monthly CSV files in this folder when present. CSV files replace the
corresponding Word-file rows so the same months are not loaded twice.

Idempotency:
- Each row is tagged with its source_file.
- Before loading a file, existing rows from that same file are deleted.
- The delete + insert is performed in a transaction, so a failed load
  does not leave that month's data partially replaced.

Assumptions:
- CSV files and Word tables use the same 11 data columns.
- Monthly CSV files are named AEFS_requests_YYYY_MM.csv.
- Monthly Word files start with a month number and contain one table.
- Do not include a source_file column in the input data; it is reserved here.
"""

from pathlib import Path
from datetime import datetime, timezone
import csv
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from reject_store import process_record


PROJECT_DIR = Path(__file__).resolve().parent
RAW_DIR = PROJECT_DIR / "data" / "raw"
DATABASE_DIR = PROJECT_DIR / "database"
LOG_DIR = PROJECT_DIR / "logs"

DB_PATH = DATABASE_DIR / "analytics.duckdb"
REJECT_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"
RUN_LOG_PATH = LOG_DIR / "run_log.csv"
TABLE_NAME = "monthly_data"
MONTHLY_CSV_PATTERN = re.compile(
    r"^AEFS_requests_\d{4}_(\d{2})\.csv$",
    re.IGNORECASE,
)
MONTHLY_DOCX_PATTERN = re.compile(r"^(\d+)\s*month\b", re.IGNORECASE)
WORD_NAMESPACE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
WORD_NAMESPACES = {"w": WORD_NAMESPACE[1:-1]}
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

LOG_FIELDS = [
    "run_timestamp_utc",
    "source_file",
    "records_in_file",
    "status",
    "message",
]


def write_run_log(source_file, record_count, status, message=""):
    """Append one result row to the CSV run log."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not RUN_LOG_PATH.exists()

    with RUN_LOG_PATH.open("a", newline="", encoding="utf-8") as log_file:
        writer = csv.DictWriter(log_file, fieldnames=LOG_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow({
            "run_timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "source_file": source_file,
            "records_in_file": record_count,
            "status": status,
            "message": message,
        })

def initialize_rejects_table(con):
    """Create the rejects table in the team analytics database."""
    schema_sql = REJECT_SCHEMA_PATH.read_text(encoding="utf-8-sig")
    con.execute(schema_sql)
    print("Rejects table initialized successfully.")

def quote_identifier(identifier):
    """Safely quote a DuckDB identifier."""
    return '"' + identifier.replace('"', '""') + '"'


def read_monthly_docx(docx_path):
    """Read a monthly Word table into a dataframe using its fixed 11-column schema."""
    with ZipFile(docx_path) as document:
        document_xml = document.read("word/document.xml")

    root = ET.fromstring(document_xml)
    tables = root.findall(".//w:tbl", WORD_NAMESPACES)
    if len(tables) != 1:
        raise ValueError(
            f"Expected exactly one data table in {docx_path.name}; found {len(tables)}."
        )

    rows = tables[0].findall("./w:tr", WORD_NAMESPACES)
    if not rows:
        raise ValueError(f"No table rows found in {docx_path.name}.")

    records = []
    for row_number, row in enumerate(rows, start=1):
        values = []
        for cell in row.findall("./w:tc", WORD_NAMESPACES):
            text = "".join(
                node.text or ""
                for node in cell.findall(".//w:t", WORD_NAMESPACES)
            ).strip()
            span_element = cell.find("./w:tcPr/w:gridSpan", WORD_NAMESPACES)
            span = (
                int(span_element.get(f"{WORD_NAMESPACE}val", "1"))
                if span_element is not None
                else 1
            )
            if span < 1:
                raise ValueError(
                    f"Invalid merged-cell width in {docx_path.name}, row {row_number}."
                )
            values.append(text)
            values.extend([""] * (span - 1))

        if len(values) != len(EXPECTED_COLUMNS) + 1:
            raise ValueError(
                f"Unexpected table width in {docx_path.name}, row {row_number}: "
                f"expected 12 columns, found {len(values)}."
            )

        values = values[:len(EXPECTED_COLUMNS)]
        if row_number == 1:
            # The seventh month's source file has a mistyped first header.
            if values[0].casefold() == "ioik":
                values[0] = "REQ_NO"
            if values != EXPECTED_COLUMNS:
                raise ValueError(
                    f"Unexpected table header in {docx_path.name}: {values}"
                )
        elif any(values):
            records.append(values)

    return pd.DataFrame(records, columns=EXPECTED_COLUMNS)


def load_one_file(con, source_path, replace_sources=()):
    """Validate and atomically replace accepted and rejected records."""

    source_name = source_path.name

    if source_path.suffix.casefold() == ".docx":
        df = read_monthly_docx(source_path)
    else:
        df = pd.read_csv(source_path, dtype=str, keep_default_na=False)

    if "source_file" in df.columns:
        raise ValueError(
            "The input data already contains a 'source_file' column."
        )

    # Ensure the source contains all expected columns.
    missing_columns = [
        column for column in EXPECTED_COLUMNS
        if column not in df.columns
    ]
    if missing_columns:
        raise ValueError(f"Missing required columns: {missing_columns}")

    df = df[EXPECTED_COLUMNS].copy()

    record_count = len(df)
    original_records = df.to_dict(orient="records")

    incoming_df = df.copy()
    incoming_df["source_file"] = source_name

    accepted_rows = []
    rejected_count = 0

    con.register("incoming_month", incoming_df)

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

        expected_columns = EXPECTED_COLUMNS + ["source_file"]

        if target_columns != expected_columns:
            raise ValueError(
                "Input schema does not match the existing DuckDB table. "
                f"Expected: {target_columns}; "
                f"received: {expected_columns}"
            )

        source_names = list(dict.fromkeys([source_name, *replace_sources]))
        placeholders = ", ".join("?" for _ in source_names)

        con.execute("BEGIN TRANSACTION")

        try:
            # Remove previous accepted and rejected records for these sources.
            con.execute(
                f"DELETE FROM {quote_identifier(TABLE_NAME)} "
                f"WHERE source_file IN ({placeholders})",
                source_names
            )

            con.execute(
                f"DELETE FROM rejects "
                f"WHERE source_filename IN ({placeholders})",
                source_names
            )

            # Validate each record and store rejected records.
            for row_number, record in enumerate(original_records, start=2):

                reason_code = process_record(
                    con,
                    record,
                    source_name,
                    row_number
                )

                if reason_code is None:
                    accepted_record = dict(record)
                    accepted_record["source_file"] = source_name
                    accepted_rows.append(accepted_record)
                else:
                    rejected_count += 1

            # Insert accepted records.
            accepted_df = pd.DataFrame(
                accepted_rows,
                columns=expected_columns
            )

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

    accepted_count = len(accepted_rows)

    print(
        f"  Accepted: {accepted_count:,} | "
        f"Rejected: {rejected_count:,}"
    )

    return record_count


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    csv_files = [
        path
        for path in RAW_DIR.glob("*.csv")
        if "target" not in path.stem.casefold()
    ]
    root_monthly_csv_files = [
        path
        for path in PROJECT_DIR.glob("*.csv")
        if MONTHLY_CSV_PATTERN.match(path.name)
    ]
    csv_files.extend(root_monthly_csv_files)

    csv_months = {
        int(MONTHLY_CSV_PATTERN.match(path.name).group(1))
        for path in csv_files
        if MONTHLY_CSV_PATTERN.match(path.name)
    }
    monthly_docx_files = [
        path
        for path in PROJECT_DIR.glob("*.docx")
        if MONTHLY_DOCX_PATTERN.match(path.stem)
    ]
    docx_by_month = {
        int(MONTHLY_DOCX_PATTERN.match(path.stem).group(1)): path.name
        for path in monthly_docx_files
    }
    fallback_docx_files = [
        path
        for path in monthly_docx_files
        if int(MONTHLY_DOCX_PATTERN.match(path.stem).group(1)) not in csv_months
    ]
    source_files = sorted(
        csv_files + fallback_docx_files,
        key=lambda path: path.name.casefold(),
    )

    if not source_files:
        print(f"No monthly CSV or Word files found in: {RAW_DIR} or {PROJECT_DIR}")
        print("Add monthly CSV files to data/raw/ or monthly Word files to this folder.")
        return 1

    con = duckdb.connect(str(DB_PATH))
    successes = 0
    failures = 0

    try:
        initialize_rejects_table(con)

        table_exists = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
            [TABLE_NAME],
        ).fetchone()[0]
        if table_exists:
            existing_sources = con.execute(
                f"SELECT DISTINCT source_file FROM {quote_identifier(TABLE_NAME)}"
            ).fetchall()
            for (source_name,) in existing_sources:
                match = MONTHLY_DOCX_PATTERN.match(Path(source_name).stem)
                if match:
                    docx_by_month.setdefault(int(match.group(1)), source_name)

        print(f"Found {len(source_files)} monthly file(s). Starting load...\n")

        for source_path in source_files:
            print(f"Loading: {source_path.name}")
            count = 0

            try:
                replace_sources = []
                csv_month_match = MONTHLY_CSV_PATTERN.match(source_path.name)
                if csv_month_match:
                    old_docx = docx_by_month.get(int(csv_month_match.group(1)))
                    if old_docx is not None:
                        replace_sources.append(old_docx)
                count = load_one_file(con, source_path, replace_sources)
                write_run_log(source_path.name, count, "SUCCESS", "Loaded/replaced successfully")
                successes += 1
                print(f"  SUCCESS — {count:,} records\n")
            except Exception as exc:
                failures += 1
                write_run_log(source_path.name, count, "FAILED", str(exc))
                print(f"  FAILED — {exc}\n")
        # Final verification by source file.
        print("Monthly record-count verification:")
        if con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
            [TABLE_NAME],
        ).fetchone()[0]:
            summary = con.execute(f"""
                SELECT source_file, COUNT(*) AS records
                FROM {quote_identifier(TABLE_NAME)}
                GROUP BY source_file
                ORDER BY source_file
            """).fetchdf()
            print(summary.to_string(index=False))
        else:
            print("No target table was created.")

        print(f"\nCompleted: {successes} successful, {failures} failed.")
        print(f"DuckDB database: {DB_PATH}")
        print(f"Run log: {RUN_LOG_PATH}")

    finally:
        con.close()

    return 0 if failures == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
