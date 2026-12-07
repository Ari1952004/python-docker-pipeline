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
- If no source files are present, an existing populated database is verified
  and left unchanged.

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


PROJECT_DIR = Path(__file__).resolve().parent
RAW_DIR = PROJECT_DIR / "data" / "raw"
DATABASE_DIR = PROJECT_DIR / "database"
LOG_DIR = PROJECT_DIR / "logs"

DB_PATH = DATABASE_DIR / "analytics.duckdb"
RUN_LOG_PATH = LOG_DIR / "run_log.csv"
TABLE_NAME = "monthly_data"
MONTHLY_CSV_PATTERN = re.compile(
    r"^AEFS_requests_(\d{4})_(\d{2})\.csv$",
    re.IGNORECASE,
)
STORED_CSV_PATTERN = re.compile(
    r"^AEFS_requests_month_\d{2}_(\d{4})_(\d{2})\.csv$",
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


def quote_identifier(identifier):
    """Safely quote a DuckDB identifier."""
    return '"' + identifier.replace('"', '""') + '"'


def month_sequence_number(year, month):
    """Return the dataset's 1-12 month number for a calendar month."""
    sequence_number = (year - 2025) * 12 + month - 10
    return sequence_number if 1 <= sequence_number <= 12 else None


def source_sequence_number(source_name):
    """Return a source file's position in the 12-month sequence when known."""
    source_path = Path(source_name)
    csv_match = (
        STORED_CSV_PATTERN.match(source_path.name)
        or MONTHLY_CSV_PATTERN.match(source_path.name)
    )
    if csv_match:
        return month_sequence_number(
            int(csv_match.group(1)),
            int(csv_match.group(2)),
        )

    docx_match = MONTHLY_DOCX_PATTERN.match(source_path.stem)
    if docx_match:
        sequence_number = int(docx_match.group(1))
        return sequence_number if 1 <= sequence_number <= 12 else None
    return None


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
    """Replace the rows previously loaded from this source, then insert its current rows."""
    source_name = source_path.name
    if source_path.suffix.casefold() == ".docx":
        df = read_monthly_docx(source_path)
    else:
        df = pd.read_csv(source_path, dtype=str, keep_default_na=False)

    if "source_file" in df.columns:
        raise ValueError(
            "The input data already contains a 'source_file' column. "
            "Rename or remove it; this column is added by the loader."
        )

    df["source_file"] = source_name
    record_count = len(df)

    con.register("incoming_month", df)
    try:
        # Create an empty target table from the first file's schema.
        con.execute(f"""
            CREATE TABLE IF NOT EXISTS {quote_identifier(TABLE_NAME)} AS
            SELECT * FROM incoming_month WHERE 1 = 0
        """)

        target_columns = [
            row[1] for row in con.execute(
                f"PRAGMA table_info({quote_identifier(TABLE_NAME)})"
            ).fetchall()
        ]
        incoming_columns = list(df.columns)

        if target_columns != incoming_columns:
            raise ValueError(
                "Input schema does not match the existing DuckDB table. "
                f"Expected columns: {target_columns}; "
                f"received columns: {incoming_columns}. "
                "Check column names and order across all monthly sources."
            )

        source_names = list(dict.fromkeys([source_name, *replace_sources]))
        placeholders = ", ".join("?" for _ in source_names)

        # Replace this source and any older format for the same month atomically.
        con.execute("BEGIN TRANSACTION")
        try:
            con.execute(
                f"DELETE FROM {quote_identifier(TABLE_NAME)} "
                f"WHERE source_file IN ({placeholders})",
                source_names,
            )
            con.execute(
                f"INSERT INTO {quote_identifier(TABLE_NAME)} "
                f"SELECT * FROM incoming_month"
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise

    finally:
        con.unregister("incoming_month")

    return record_count


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    csv_candidates = [
        path
        for path in RAW_DIR.glob("*.csv")
        if MONTHLY_CSV_PATTERN.match(path.name)
    ]
    csv_candidates.extend(
        path
        for path in PROJECT_DIR.glob("*.csv")
        if MONTHLY_CSV_PATTERN.match(path.name)
    )
    csv_candidates.extend(
        path
        for path in PROJECT_DIR.parent.glob("*.csv")
        if MONTHLY_CSV_PATTERN.match(path.name)
    )
    csv_files = []
    csv_periods = set()
    for path in csv_candidates:
        match = MONTHLY_CSV_PATTERN.match(path.name)
        period = (int(match.group(1)), int(match.group(2)))
        if period not in csv_periods:
            csv_files.append(path)
            csv_periods.add(period)

    csv_months = set()
    for year, month in csv_periods:
        sequence_number = month_sequence_number(year, month)
        if sequence_number is not None:
            csv_months.add(sequence_number)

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
        if DB_PATH.is_file():
            with duckdb.connect(str(DB_PATH), read_only=True) as con:
                table_exists = con.execute(
                    "SELECT COUNT(*) FROM information_schema.tables "
                    "WHERE table_name = ?",
                    [TABLE_NAME],
                ).fetchone()[0]
                if table_exists:
                    total_records = con.execute(
                        f"SELECT COUNT(*) FROM {quote_identifier(TABLE_NAME)}"
                    ).fetchone()[0]
                    if total_records:
                        summary = con.execute(f"""
                            SELECT source_file, COUNT(*) AS records
                            FROM {quote_identifier(TABLE_NAME)}
                            GROUP BY source_file
                            ORDER BY source_file
                        """).fetchdf()
                        print(
                            "No monthly input files found. The existing database "
                            f"already contains {total_records:,} records; no rows "
                            "were changed."
                        )
                        print(summary.to_string(index=False))
                        print(f"\nDuckDB database: {DB_PATH}")
                        return 0

        print(
            "No monthly CSV or Word files found in "
            f"{RAW_DIR}, {PROJECT_DIR}, or {PROJECT_DIR.parent}."
        )
        print("Add monthly CSV files to data/raw/ or monthly Word files to this folder.")
        return 1

    con = duckdb.connect(str(DB_PATH))
    successes = 0
    failures = 0
    existing_csv_sources_by_period = {}

    try:
        table_exists = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
            [TABLE_NAME],
        ).fetchone()[0]
        if table_exists:
            existing_sources = con.execute(
                f"SELECT DISTINCT source_file FROM {quote_identifier(TABLE_NAME)}"
            ).fetchall()
            for (source_name,) in existing_sources:
                source_path = Path(source_name)
                docx_match = MONTHLY_DOCX_PATTERN.match(source_path.stem)
                if docx_match:
                    docx_by_month.setdefault(int(docx_match.group(1)), source_name)

                csv_match = (
                    STORED_CSV_PATTERN.match(source_path.name)
                    or MONTHLY_CSV_PATTERN.match(source_path.name)
                )
                if csv_match:
                    period = (int(csv_match.group(1)), int(csv_match.group(2)))
                    existing_csv_sources_by_period.setdefault(period, []).append(
                        source_name
                    )

        print(f"Found {len(source_files)} monthly file(s). Starting load...\n")

        for source_path in source_files:
            csv_month_match = MONTHLY_CSV_PATTERN.match(source_path.name)
            sequence_number = None
            if csv_month_match:
                sequence_number = month_sequence_number(
                    int(csv_month_match.group(1)),
                    int(csv_month_match.group(2)),
                )
            if sequence_number is None:
                print(f"Loading: {source_path.name}")
            else:
                print(f"Loading Month {sequence_number:02d}: {source_path.name}")
            count = 0

            try:
                replace_sources = []
                if csv_month_match:
                    year = int(csv_month_match.group(1))
                    month = int(csv_month_match.group(2))
                    period = (year, month)
                    replace_sources.extend(
                        existing_csv_sources_by_period.get(period, [])
                    )

                    sequence_number = month_sequence_number(year, month)
                    old_docx = docx_by_month.get(sequence_number)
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
            """).fetchall()
            summary.sort(
                key=lambda row: (
                    source_sequence_number(row[0]) is None,
                    source_sequence_number(row[0]) or 0,
                    row[0].casefold(),
                )
            )
            for source_name, record_count in summary:
                sequence_number = source_sequence_number(source_name)
                if sequence_number is None:
                    print(f"{source_name}: {record_count:,} records")
                else:
                    print(
                        f"Month {sequence_number:02d} ({source_name}): "
                        f"{record_count:,} records"
                    )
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
