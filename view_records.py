from pathlib import Path
import re

import duckdb


DATABASE_PATH = Path(__file__).resolve().parent / "database" / "analytics.duckdb"
OUTPUT_PATH = Path(__file__).resolve().parent / "monthly_record_counts_ordered.csv"
MONTH_PATTERN = re.compile(
    r"^AEFS_requests(?:_month_\d{2})?_(\d{4})_(\d{2})\.csv$",
    re.IGNORECASE,
)
MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def month_sequence(source_file):
    match = MONTH_PATTERN.match(source_file)
    if not match:
        return None, "Other"

    year, month = (int(value) for value in match.groups())
    sequence = (year - 2025) * 12 + month - 10
    if 1 <= sequence <= 12:
        return sequence, f"{MONTH_NAMES[month - 1]} {year}"
    return None, "Other"


def main():
    with duckdb.connect(str(DATABASE_PATH), read_only=True) as connection:
        monthly_summary = connection.execute("""
            SELECT source_file, COUNT(*) AS records
            FROM monthly_data
            GROUP BY source_file
        """).fetchdf()

    month_details = monthly_summary["source_file"].map(month_sequence)
    monthly_summary["month"] = month_details.map(lambda details: details[0])
    monthly_summary["calendar_month"] = month_details.map(lambda details: details[1])
    ordered_summary = (
        monthly_summary.dropna(subset=["month"])
        .sort_values("month")
        .loc[:, ["month", "calendar_month", "records", "source_file"]]
        .reset_index(drop=True)
    )

    ordered_summary.to_csv(OUTPUT_PATH, index=False)

    print("Monthly record counts (Month 1-12):")
    print(ordered_summary.to_string(index=False))
    print(f"\nTotal records: {ordered_summary['records'].sum():,}")
    print(f"Output: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
