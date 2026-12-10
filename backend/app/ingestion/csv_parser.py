import csv
import re
from io import BytesIO, StringIO
from pathlib import Path

import pandas as pd
from sqlalchemy import inspect

from app.database.connection import engine, PROJECT_ROOT

# Folder containing the original VoltKart CSV files
CSV_DIR = (
    PROJECT_ROOT
    / "data"
    / "source"
    / "VoltKart_Sample_Bundle"
    / "tables"
)

REQUIRED_JOIN_COLUMNS = {
    "customers": {"customer_id"},
    "orders": {"order_id", "customer_id", "store_id"},
    "order_items": {"order_item_id", "order_id", "product_id"},
    "products": {"product_id"},
    "returns": {"return_id", "order_item_id"},
    "stores": {"store_id"}
}


def parse_uploaded_csv(filename: str, content: bytes):
    table_name = Path(filename).stem.strip().lower()
    if not re.fullmatch(r"[a-zA-Z0-9_]+", table_name):
        raise ValueError("Invalid CSV filename for database table.")

    try:
        header_text = content.decode("utf-8-sig")
        headers = next(csv.reader(StringIO(header_text), strict=True))
    except (UnicodeDecodeError, csv.Error, StopIteration) as exc:
        raise ValueError("Unable to read the uploaded CSV header.") from exc

    normalized_headers = [
        header.strip().lower()
        for header in headers
    ]

    if not normalized_headers or any(not header for header in normalized_headers):
        raise ValueError("CSV column names cannot be empty.")

    if len(set(normalized_headers)) != len(normalized_headers):
        raise ValueError("CSV contains duplicate column names.")

    try:
        dataframe = pd.read_csv(BytesIO(content))
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise ValueError("Unable to parse the uploaded CSV file.") from exc

    dataframe.columns = normalized_headers
    if dataframe.empty:
        raise ValueError("CSV contains no data.")

    required_columns = REQUIRED_JOIN_COLUMNS.get(table_name, set())
    missing_columns = sorted(required_columns - set(normalized_headers))
    if missing_columns:
        raise ValueError(
            f"{table_name}.csv is missing required join columns: "
            f"{', '.join(missing_columns)}."
        )

    return table_name, dataframe


def load_csv_files():
    if not CSV_DIR.exists():
        raise FileNotFoundError(
            f"CSV folder not found: {CSV_DIR}"
        )

    csv_files = list(CSV_DIR.glob("*.csv"))

    if not csv_files:
        raise FileNotFoundError(
            f"No CSV files found in {CSV_DIR}"
        )

    loaded_tables = []
    existing_tables = set(inspect(engine).get_table_names())

    for file_path in csv_files:
        table_name, dataframe = parse_uploaded_csv(
            file_path.name,
            file_path.read_bytes()
        )

        if table_name in existing_tables:
            loaded_tables.append({
                "table": table_name,
                "skipped": True
            })
            continue

        dataframe.to_sql(
            table_name,
            con=engine,
            if_exists="fail",
            index=False
        )
        existing_tables.add(table_name)

        loaded_tables.append({
            "table": table_name,
            "rows": len(dataframe),
            "columns": list(dataframe.columns)
        })

    return loaded_tables