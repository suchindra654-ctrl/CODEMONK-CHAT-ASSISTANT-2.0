import pytest
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.services import sql_service


@pytest.fixture
def database(monkeypatch):
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE widgets (widget_id INTEGER, name TEXT)"
        ))
        connection.execute(text(
            "INSERT INTO widgets VALUES (1, 'VoltKart')"
        ))

    monkeypatch.setattr(sql_service, "engine", engine)
    yield engine
    engine.dispose()


def test_select_query_runs_read_only_and_resets_connection(database, monkeypatch):
    original_read_sql = sql_service.pd.read_sql_query

    def assert_query_only_enabled(query, connection, **kwargs):
        assert connection.exec_driver_sql(
            "PRAGMA query_only"
        ).scalar_one() == 1
        return original_read_sql(query, connection, **kwargs)

    monkeypatch.setattr(
        sql_service.pd,
        "read_sql_query",
        assert_query_only_enabled
    )

    result = sql_service.execute_sql_query(
        "SELECT name FROM widgets WHERE widget_id = :widget_id",
        {"widget_id": 1}
    )

    assert result.to_dict(orient="records") == [{"name": "VoltKart"}]

    with database.connect() as connection:
        assert connection.exec_driver_sql(
            "PRAGMA query_only"
        ).scalar_one() == 0


@pytest.mark.parametrize(
    "query",
    [
        "",
        "   ",
        "INSERT INTO widgets VALUES (2, 'unsafe')",
        "UPDATE widgets SET name = 'unsafe'",
        "DELETE FROM widgets",
        "DROP TABLE widgets",
        "SELECT 1; DELETE FROM widgets",
        "SELECT 1; SELECT 2"
    ]
)
def test_rejects_empty_and_mutating_queries(database, query):
    with pytest.raises(ValueError):
        sql_service.execute_sql_query(query)

    with database.connect() as connection:
        assert connection.execute(
            text("SELECT COUNT(*) FROM widgets")
        ).scalar_one() == 1


@pytest.mark.parametrize(
    "query",
    [
        "SELECT FROM widgets",
        "SELECT * FROM missing_table",
        "SELECT missing_column FROM widgets"
    ]
)
def test_reports_malformed_or_unknown_sql(database, query):
    with pytest.raises((ValueError, SQLAlchemyError, pd.errors.DatabaseError)):
        sql_service.execute_sql_query(query)

    with database.connect() as connection:
        assert connection.exec_driver_sql(
            "PRAGMA query_only"
        ).scalar_one() == 0


def test_query_tables_are_limited_to_live_user_schema(database):
    with database.begin() as connection:
        connection.execute(text(
            "CREATE TABLE chat_messages (content TEXT)"
        ))

    with pytest.raises(ValueError, match="outside the available data schema"):
        sql_service.execute_sql_query("SELECT content FROM chat_messages")


def test_cte_and_sql_string_literals_pass_schema_validation(database):
    result = sql_service.execute_sql_query(
        "WITH summary AS (SELECT name FROM widgets) "
        "SELECT name FROM summary WHERE 'FROM chats' = 'FROM chats'"
    )

    assert result.to_dict(orient="records") == [{"name": "VoltKart"}]


def test_sqlite_connection_level_read_only_guard(database):
    with database.connect() as connection:
        connection.exec_driver_sql("PRAGMA query_only = ON")
        with pytest.raises(OperationalError):
            connection.execute(
                text("DELETE FROM widgets WHERE widget_id = 1")
            )
        connection.exec_driver_sql("PRAGMA query_only = OFF")

    with database.connect() as connection:
        assert connection.execute(
            text("SELECT COUNT(*) FROM widgets")
        ).scalar_one() == 1


def test_database_schema_includes_uploaded_tables_but_hides_app_tables(database):
    with database.begin() as connection:
        connection.execute(text(
            "CREATE TABLE uploaded_sales (region TEXT, revenue REAL)"
        ))
        connection.execute(text(
            "CREATE TABLE chats (chat_id TEXT)"
        ))
        connection.execute(text(
            "CREATE TABLE uploaded_files (stored_filename TEXT)"
        ))

    schema = sql_service.get_database_schema()

    assert "widgets" in schema
    assert "uploaded_sales" in schema
    assert "chats" not in schema
    assert "uploaded_files" not in schema


def test_shared_id_relationships_are_exposed_for_join_planning(database):
    with database.begin() as connection:
        connection.execute(text(
            "CREATE TABLE uploaded_orders (order_id INTEGER, customer_id INTEGER)"
        ))
        connection.execute(text(
            "CREATE TABLE uploaded_items (order_id INTEGER, product_id INTEGER)"
        ))
        connection.execute(text(
            "CREATE TABLE uploaded_products (product_id INTEGER, name TEXT)"
        ))

    relationships = sql_service.get_database_relationships()

    assert "uploaded_items.order_id = uploaded_orders.order_id" in relationships
    assert "uploaded_items.product_id = uploaded_products.product_id" in relationships


def test_query_join_must_use_a_shared_id_key():
    schema = {
        "orders": [{"name": "order_id"}, {"name": "customer_id"}],
        "customers": [{"name": "customer_id"}, {"name": "name"}],
        "products": [{"name": "product_id"}, {"name": "name"}],
    }

    sql_service.validate_query_tables(
        "SELECT o.order_id FROM orders o "
        "JOIN customers c ON o.customer_id = c.customer_id",
        schema
    )

    with pytest.raises(ValueError, match="shared \\*_id key"):
        sql_service.validate_query_tables(
            "SELECT o.order_id FROM orders o "
            "JOIN products p ON o.order_id = p.product_id",
            schema
        )
