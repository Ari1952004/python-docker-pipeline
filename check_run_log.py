
import duckdb

con = duckdb.connect("database/analytics.duckdb")

result = con.execute("""
    SELECT
        run_id,
        run_timestamp_utc,
        source_file,
        rows_read,
        rows_loaded,
        rows_set_aside,
        status,
        message
    FROM run_log
    ORDER BY run_id DESC
""").df()

print(result.to_string(index=False))

con.close()
