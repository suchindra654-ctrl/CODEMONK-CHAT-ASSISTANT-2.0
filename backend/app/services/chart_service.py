
import json
import re

import pandas as pd

from app.services.llm_client import get_llm
from app.services.sql_service import (
    execute_sql_query,
    format_database_schema,
    get_database_schema,
)


SUPPORTED_CHART_TYPES = {"bar", "line", "pie"}


def _bundled_chart_data(chart_type: str):
    if chart_type in {"bar", "pie"}:

        query = """
            SELECT
                p.category AS category,
                ROUND(
                    SUM(
                        oi.quantity *
                        oi.unit_price_inr *
                        (
                            1 - COALESCE(
                                oi.discount_pct,
                                0
                            ) / 100.0
                        )
                    ),
                    2
                ) AS revenue_inr

            FROM orders o

            JOIN order_items oi
                ON o.order_id = oi.order_id

            JOIN products p
                ON oi.product_id = p.product_id

            WHERE o.order_status = 'Delivered'
              AND o.order_date >= '2025-01-01'
              AND o.order_date < '2026-01-01'

            GROUP BY p.category

            ORDER BY revenue_inr DESC
        """

        df = execute_sql_query(query)

        return {
            "chart_type": chart_type,

            "title": (
                "Revenue by Product Category in 2025"
                if chart_type == "bar"
                else
                "Revenue Distribution by Product Category in 2025"
            ),

            "x_key": "category",
            "y_key": "revenue_inr",

            "data": df.to_dict(orient="records"),

            "unit": "INR",

            "sql_query": query,

            "tables": [
                "orders",
                "order_items",
                "products"
            ],
        }

    if chart_type == "line":

        query = """
            SELECT
                strftime(
                    '%Y-%m',
                    o.order_date
                ) AS month,

                SUM(oi.quantity) AS units_sold

            FROM orders o

            JOIN order_items oi
                ON o.order_id = oi.order_id

            JOIN products p
                ON oi.product_id = p.product_id

            WHERE o.order_status = 'Delivered'
              AND LOWER(p.category) LIKE '%smartphone%'
              AND o.order_date >= '2025-01-01'
              AND o.order_date < '2026-01-01'

            GROUP BY strftime(
                '%Y-%m',
                o.order_date
            )

            ORDER BY month
        """

        df = execute_sql_query(query)

        return {
            "chart_type": "line",

            "title": "Monthly Smartphone Units Sold in 2025",

            "x_key": "month",
            "y_key": "units_sold",

            "data": df.to_dict(orient="records"),

            "unit": "units",

            "sql_query": query,

            "tables": [
                "orders",
                "order_items",
                "products"
            ],
        }

    raise ValueError(
        f"Unsupported chart type: {chart_type}"
    )


def _generated_chart_data(chart_type: str, question: str, schema: dict):
    if not schema:
        raise ValueError("No queryable data tables are available.")

    prompt = f"""
Create a chart from the available SQLite data for the user's request.
Use only the tables and columns in this live schema:
{format_database_schema(schema)}

Return ONLY one JSON object with these fields:
{{
  "sql_query": "one read-only SELECT query",
  "chart_type": "bar, line, or pie",
  "title": "short chart title",
  "x_key": "result column for labels",
  "y_key": "numeric result column",
  "unit": "optional unit or empty string"
}}

Requirements:
- The requested chart type is "{chart_type}".
- If it is "auto", choose bar, line, or pie based on the request and data.
- For any other requested type, use exactly that type.
- Query only schema-listed tables and columns. Do not invent values,
  tables, or join keys.
- Calculate aggregates in SQL and return no more than 100 grouped rows.
- The SQL must be a single SELECT or WITH query with no write operations.
- Use clear aliases for the x and y result columns.

User request: {question}
"""

    response = get_llm().invoke(prompt)
    content = response.content
    if isinstance(content, list):
        content = "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    content = str(content).strip()
    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        raise ValueError("Chart generator returned invalid JSON.")

    try:
        generated = json.loads(match.group())
    except json.JSONDecodeError as exc:
        raise ValueError("Chart generator returned invalid JSON.") from exc

    query = generated.get("sql_query")
    generated_type = generated.get("chart_type")
    x_key = generated.get("x_key")
    y_key = generated.get("y_key")

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Chart generator did not provide a SQL query.")
    if generated_type not in SUPPORTED_CHART_TYPES:
        raise ValueError("Chart generator selected an unsupported chart type.")
    if chart_type != "auto" and generated_type != chart_type:
        raise ValueError("Chart generator did not use the requested chart type.")
    if not isinstance(x_key, str) or not isinstance(y_key, str):
        raise ValueError("Chart generator did not identify chart columns.")

    query = query.strip()
    if query.endswith(";"):
        query = query[:-1].rstrip()
    if ";" in query:
        raise ValueError("Chart query must contain a single SQL statement.")

    executed_query = (
        f"SELECT * FROM ({query}) AS generated_chart LIMIT 100"
    )
    result = execute_sql_query(executed_query)
    if x_key not in result.columns or y_key not in result.columns:
        raise ValueError("Generated chart columns are missing from the query results.")

    if not result.empty:
        numeric_values = pd.to_numeric(result[y_key], errors="coerce")
        if numeric_values.isna().any():
            raise ValueError("The chart's value column must contain numeric data.")
        result[y_key] = numeric_values

    tables = sorted(
        table
        for table in schema
        if re.search(
            rf"(?<![\w]){re.escape(table)}(?![\w])",
            query,
            re.IGNORECASE
        )
    )
    title = generated.get("title")
    unit = generated.get("unit", "")

    return {
        "chart_type": generated_type,
        "title": title if isinstance(title, str) and title.strip() else "Data chart",
        "x_key": x_key,
        "y_key": y_key,
        "data": result.to_dict(orient="records"),
        "unit": unit if isinstance(unit, str) else "",
        "sql_query": executed_query,
        "tables": tables,
    }


def get_chart_data(chart_type: str, question: str | None = None):
    """Build a bundled deterministic chart or generate one from live tables."""
    if chart_type not in SUPPORTED_CHART_TYPES | {"auto"}:
        raise ValueError(f"Unsupported chart type: {chart_type}")

    if question is None:
        if chart_type == "auto":
            raise ValueError("A question is required for automatic charting.")
        return _bundled_chart_data(chart_type)

    schema = get_database_schema()
    normalized_question = question.lower()
    years = set(re.findall(r"\b20\d{2}\b", normalized_question))
    matches_bundled_year = not years or years == {"2025"}
    explicitly_uploaded = "upload" in normalized_question
    has_bundled_sales_tables = {
        "orders",
        "order_items",
        "products",
    }.issubset(schema)

    if has_bundled_sales_tables and matches_bundled_year and not explicitly_uploaded:
        category_revenue = (
            "revenue" in normalized_question
            and any(word in normalized_question for word in (
                "product category",
                "product categories",
                "category",
                "categories",
            ))
        )
        monthly_smartphone_units = (
            "smartphone" in normalized_question
            and any(word in normalized_question for word in (
                "month",
                "monthly",
                "per month",
            ))
            and any(word in normalized_question for word in (
                "units sold",
                "sales",
            ))
        )

        if category_revenue and chart_type in {"bar", "pie"}:
            return _bundled_chart_data(chart_type)
        if monthly_smartphone_units and chart_type == "line":
            return _bundled_chart_data(chart_type)

    return _generated_chart_data(chart_type, question, schema)
