
from pathlib import Path
import duckdb

PROJECT_DIR = Path(__file__).resolve().parent

DATABASE_DIR = PROJECT_DIR / "database"
DB_PATH = DATABASE_DIR / "analytics.duckdb"
SCHEMA_PATH = PROJECT_DIR / "sql" / "schema.sql"

def main():
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(DB_PATH))

    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8-sig")
        con.execute(schema_sql)

        print("Rejects table created successfully!")

        columns = con.execute(
            "PRAGMA table_info('rejects')"
        ).fetchall()

        print("\nRejects table structure:")
        for column in columns:
            print(f"{column[1]} - {column[2]}")

    finally:
        con.close()

if __name__ == "__main__":
    main()
