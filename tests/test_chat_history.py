import json

from sqlalchemy import create_engine, text

from app.database import chat_models
from app.services import chat_history


def install_engine(monkeypatch, path):
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    monkeypatch.setattr(chat_models, "engine", engine)
    monkeypatch.setattr(chat_history, "engine", engine)
    return engine


def test_chat_messages_and_chart_data_persist_across_engine_restart(
    tmp_path,
    monkeypatch
):
    database_path = tmp_path / "chats.db"
    engine = install_engine(monkeypatch, database_path)

    chat_history.create_chat("chat-a", "First chat")
    chat_history.save_message("chat-a", "user", "Show revenue.")
    chat_history.save_message(
        "chat-a",
        "assistant",
        "Here is the chart.",
        citations=[{"citation_id": "SQL-1"}],
        chart_data={
            "chart_type": "bar",
            "data": [{"category": "Phones", "revenue_inr": 10}]
        },
        sql_query="SELECT category, SUM(revenue) FROM uploaded_sales GROUP BY category"
    )

    engine.dispose()
    restarted_engine = install_engine(monkeypatch, database_path)
    restored = chat_history.get_chat_messages("chat-a")

    assert len(restored["messages"]) == 2
    assert restored["messages"][0]["timestamp"]
    assert restored["messages"][1]["citations"] == [
        {"citation_id": "SQL-1"}
    ]
    assert restored["messages"][1]["chart_data"]["chart_type"] == "bar"
    assert restored["messages"][1]["sql_query"] == (
        "SELECT category, SUM(revenue) FROM uploaded_sales GROUP BY category"
    )

    restarted_engine.dispose()


def test_chats_are_isolated_and_delete_removes_only_selected_chat(
    tmp_path,
    monkeypatch
):
    engine = install_engine(monkeypatch, tmp_path / "isolated.db")

    chat_history.save_message("chat-a", "user", "Question A")
    chat_history.save_message("chat-b", "user", "Question B")

    assert [
        message["content"]
        for message in chat_history.get_chat_messages("chat-a")["messages"]
    ] == ["Question A"]
    assert chat_history.delete_chat("chat-a") is True
    assert chat_history.get_chat_messages("chat-a") is None
    assert [
        message["content"]
        for message in chat_history.get_chat_messages("chat-b")["messages"]
    ] == ["Question B"]

    engine.dispose()


def test_existing_chat_schema_migrates_message_timestamps(
    tmp_path,
    monkeypatch
):
    engine = install_engine(monkeypatch, tmp_path / "legacy.db")
    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE chats (
                chat_id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New Chat',
                created_at TEXT,
                updated_at TEXT
            )
        """))
        connection.execute(text("""
            CREATE TABLE chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                citations TEXT DEFAULT '[]',
                created_at TEXT
            )
        """))
        connection.execute(text(
            "INSERT INTO chats VALUES ('legacy', 'Legacy', '2025-01-01', '2025-01-01')"
        ))
        connection.execute(text("""
            INSERT INTO chat_messages (chat_id, role, content, created_at)
            VALUES ('legacy', 'user', 'Old message', '2025-01-02')
        """))

    chat_models.create_chat_tables()
    restored = chat_history.get_chat_messages("legacy")

    assert restored["messages"][0]["timestamp"] == "2025-01-02"
    assert restored["messages"][0]["chart_data"] is None
    assert restored["messages"][0]["sql_query"] is None

    engine.dispose()
