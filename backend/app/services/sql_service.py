
import re
import pandas as pd
import sqlglot
from sqlglot import exp
from sqlalchemy import inspect, text

from app.database.connection import engine

SYSTEM_TABLES = {
    "chats",
    "chat_messages",
    "uploaded_files",
}


def get_database_schema():
    """Return user-data table columns while excluding application state."""
    inspector = inspect(engine)
    schema = {}

    for table_name in sorted(inspector.get_table_names()):
        if table_name.lower() in SYSTEM_TABLES or table_name.startswith("sqlite_"):
            continue

        schema[table_name] = [
            {
                "name": column["name"],
                "type": str(column["type"])
            }
            for column in inspector.get_columns(table_name)
        ]

    return schema


def format_database_schema(schema=None):
    schema = get_database_schema() if schema is None else schema
    return "\n".join(
        f"{table} ({', '.join(column['name'] + ' ' + column['type'] for column in columns)})"
        for table, columns in sorted(schema.items())
    ) or "(no queryable data tables)"


def get_database_relationships(schema=None):
    schema = get_database_schema() if schema is None else schema
    tables_by_key = {}

    for table, columns in schema.items():
        for column in columns:
            name = column["name"].lower()
            if name.endswith("_id"):
                tables_by_key.setdefault(name, []).append(table)

    relationships = []
    for column, tables in tables_by_key.items():
        for index, first_table in enumerate(sorted(set(tables))):
            for second_table in sorted(set(tables))[index + 1:]:
                relationships.append(
                    f"{first_table}.{column} = {second_table}.{column}"
                )

    return sorted(relationships)


def validate_query_tables(query: str, schema=None):
    schema = get_database_schema() if schema is None else schema
    try:
        statements = sqlglot.parse(query, read="sqlite")
    except sqlglot.errors.ParseError as exc:
        raise ValueError("SQL query could not be parsed.") from exc

    if len(statements) != 1 or statements[0] is None:
        raise ValueError("Exactly one SQL query is required.")

    expression = statements[0]
    if not isinstance(expression, exp.Query):
        raise ValueError("Only read-only SELECT queries are allowed.")

    cte_names = {
        cte.args["alias"].this.name.lower()
        for cte in expression.find_all(exp.CTE)
        if cte.args.get("alias") is not None
    }
    tables = [
        table for table in expression.find_all(exp.Table)
        if table.name.lower() not in cte_names
    ]
    allowed_tables = {table.lower() for table in schema}
    referenced_tables = {table.name.lower() for table in tables}
    unknown_tables = referenced_tables - allowed_tables
    if unknown_tables:
        raise ValueError(
            "Query references tables outside the available data schema: "
            + ", ".join(sorted(unknown_tables))
        )

    alias_to_table = {}
    for table in tables:
        table_name = table.name.lower()
        for alias in (table.name, table.alias_or_name):
            alias = alias.lower()
            previous = alias_to_table.get(alias)
            if previous is not None and previous != table_name:
                raise ValueError(
                    "SQL table aliases must be unique to validate joins."
                )
            alias_to_table[alias] = table_name

    relationships = {
        frozenset(
            (table, column_name)
            for table in tables_for_column
        )
        for column_name, tables_for_column in _tables_by_shared_id(schema).items()
        if len(tables_for_column) > 1
    }
    for join in expression.find_all(exp.Join):
        joined_table = join.this
        if not isinstance(joined_table, exp.Table):
            raise ValueError(
                "Joins to subqueries or CTEs cannot be verified."
            )
        if joined_table.name.lower() in cte_names:
            raise ValueError("Joins to CTEs cannot be verified.")

        on_clause = join.args.get("on")
        if on_clause is None:
            raise ValueError("Each JOIN must have an explicit ON condition.")

        valid_shared_key = False
        for equality in on_clause.find_all(exp.EQ):
            left = equality.this
            right = equality.expression
            if not isinstance(left, exp.Column) or not isinstance(right, exp.Column):
                continue
            left_table = alias_to_table.get(left.table.lower())
            right_table = alias_to_table.get(right.table.lower())
            if not left_table or not right_table:
                continue
            if frozenset((
                (left_table, left.name.lower()),
                (right_table, right.name.lower())
            )) in relationships:
                valid_shared_key = True
                break

        if not valid_shared_key:
            raise ValueError(
                "JOIN condition must use a shared *_id key present in the schema."
            )


def execute_sql_query(query: str, params: dict | None = None):
    """Execute a read-only SQL query against the VoltKart database."""

    query = query.strip()

    if not query:
        raise ValueError("SQL query cannot be empty")

    if not re.match(r"^(SELECT|WITH)\b", query, re.IGNORECASE):
        raise ValueError("Only SELECT queries are allowed")

    # Reject multiple statements.
    if ";" in query.rstrip(";"):
        raise ValueError("Multiple SQL statements are not allowed")

    blocked = re.compile(
        r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|"
        r"REPLACE|ATTACH|DETACH|PRAGMA|VACUUM)\b",
        re.IGNORECASE
    )

    if blocked.search(query):
        raise ValueError("Unsafe SQL operation detected")

    validate_query_tables(query)

    with engine.connect() as connection:
        connection.execute(text("PRAGMA query_only = ON"))

        try:
            result = pd.read_sql_query(
                text(query),
                connection,
                params=params or {}
            )
        finally:
            connection.execute(text("PRAGMA query_only = OFF"))

    return result


def _tables_by_shared_id(schema):
    tables_by_key = {}
    for table, columns in schema.items():
        for column in columns:
            name = column["name"].lower()
            if name.endswith("_id"):
                tables_by_key.setdefault(name, []).append(table.lower())
    return tables_by_key
