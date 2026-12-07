from pathlib import Path

import duckdb


DATABASE_PATH = Path(__file__).resolve().parent / "database" / "analytics.duckdb"


def main():
    with duckdb.connect(str(DATABASE_PATH), read_only=True) as connection:
        records = connection.execute("""
            SELECT *
            FROM monthly_data
            ORDER BY source_file, REQ_NO
            LIMIT 20
        """).fetchdf()

    print(records.to_string(index=False))


if __name__ == "__main__":
    main()
