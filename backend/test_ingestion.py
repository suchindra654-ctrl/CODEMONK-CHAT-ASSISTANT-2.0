from app.ingestion.csv_parser import load_csv_files
from app.services.sql_service import execute_sql_query

print("\n========== CSV INGESTION ==========")

tables = load_csv_files()

print("\n========== LOADED TABLES ==========")

for table in tables:
    print(
        f"{table['table']} | "
        f"Rows: {table['rows']} | "
        f"Columns: {table['columns']}"
    )

print("\n========== SQL TEST ==========")

result = execute_sql_query(
    "SELECT name FROM sqlite_master "
    "WHERE type='table' ORDER BY name"
)

print(result)

print("\n========== CUSTOMER TEST ==========")

result = execute_sql_query(
    "SELECT * FROM customers LIMIT 5"
)

print(result)