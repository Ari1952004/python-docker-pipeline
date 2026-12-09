
from pathlib import Path
import subprocess
import sys

import duckdb


PROJECT_ROOT = Path(__file__).resolve().parent
LOADER_PATH = PROJECT_ROOT / "Loaded 12 moths of data" / "load_data.py"
DB_PATH = (
    PROJECT_ROOT
    / "Loaded 12 moths of data"
    / "database"
    / "analytics.duckdb"
)
SQL_DIR = PROJECT_ROOT / "sql"

SQL_FILES = [
    "dim_site.sql",
    "dim_category.sql",
    "dim_calendar.sql",
    "fact_requests.sql",
    "fact_daily_site_category.sql",
    "fact_monthly_site_statement.sql",
    "weekly_site_summary.sql",
]


def main():
    print("================================")
    print("       DATA PIPELINE")
    print("================================")

    # Step 1: Run the existing monthly data loader.
    print("\nStep 1: Running monthly data loader...")

    result = subprocess.run(
        [sys.executable, str(LOADER_PATH)],
        cwd=PROJECT_ROOT,
    )

    if result.returncode != 0:
        print("\nPipeline stopped: monthly data loader failed.")
        return result.returncode

    # Step 2: Execute the documented SQL files.
    print("\nStep 2: Creating dimension and fact tables...")

    con = duckdb.connect(str(DB_PATH))

    try:
        for file_name in SQL_FILES:
            sql_path = SQL_DIR / file_name

            if not sql_path.exists():
                raise FileNotFoundError(
                    f"SQL file not found: {sql_path}"
                )

            sql_script = sql_path.read_text(encoding="utf-8")
            con.execute(sql_script)

            print(f"SUCCESS: {file_name}")

        # Step 3: Verify created tables.
        print("\nStep 3: Verifying database tables...")

        tables = con.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'main'
            ORDER BY table_name
        """).fetchall()

        for (table_name,) in tables:
            print(f" - {table_name}")

    except Exception as exc:
        print(f"\nPipeline failed: {exc}")
        return 1

    finally:
        con.close()

    print("\nPipeline execution completed successfully!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
