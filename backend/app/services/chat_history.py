
import json
from datetime import datetime, timezone

from sqlalchemy import text

from app.database.connection import engine
from app.database.chat_models import create_chat_tables


def current_timestamp():
    """Return the current UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


def create_chat(chat_id, title="New Chat"):
    """Create a new chat if it does not already exist."""
    create_chat_tables()

    timestamp = current_timestamp()

    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT OR IGNORE INTO chats (
                    chat_id,
                    title,
                    created_at,
                    updated_at
                )
                VALUES (
                    :chat_id,
                    :title,
                    :timestamp,
                    :timestamp
                )
            """),
            {
                "chat_id": chat_id,
                "title": title,
                "timestamp": timestamp
            }
        )


def save_message(
    chat_id,
    role,
    content,
    citations=None,
    chart_data=None,
    sql_query=None
):
    """
    Save a user or assistant message.

    Stores:
    - Message content
    - Citations as JSON
    - Chart data as JSON
    - Executed SQL query, when present
    - Mandatory timestamp
    """

    create_chat_tables()

    if role not in ("user", "assistant"):
        raise ValueError("Role must be 'user' or 'assistant'")

    timestamp = current_timestamp()

    citations_json = json.dumps(
        citations or [],
        ensure_ascii=False
    )

    chart_json = (
        json.dumps(chart_data, ensure_ascii=False)
        if chart_data is not None
        else None
    )

    with engine.begin() as conn:

        # Ensure the chat exists.
        conn.execute(
            text("""
                INSERT OR IGNORE INTO chats (
                    chat_id,
                    title,
                    created_at,
                    updated_at
                )
                VALUES (
                    :chat_id,
                    'New Chat',
                    :timestamp,
                    :timestamp
                )
            """),
            {
                "chat_id": chat_id,
                "timestamp": timestamp
            }
        )

        # Save the message, including the required timestamp.
        conn.execute(
            text("""
                INSERT INTO chat_messages (
                    chat_id,
                    role,
                    content,
                    citations,
                    chart_data,
                    sql_query,
                    timestamp
                )
                VALUES (
                    :chat_id,
                    :role,
                    :content,
                    :citations,
                    :chart_data,
                    :sql_query,
                    :timestamp
                )
            """),
            {
                "chat_id": chat_id,
                "role": role,
                "content": content,
                "citations": citations_json,
                "chart_data": chart_json,
                "sql_query": sql_query,
                "timestamp": timestamp
            }
        )

        # Update chat title using its first user message.
        if role == "user":
            conn.execute(
                text("""
                    UPDATE chats
                    SET
                        title = CASE
                            WHEN title = 'New Chat'
                            THEN SUBSTR(:title, 1, 60)
                            ELSE title
                        END,
                        updated_at = :timestamp
                    WHERE chat_id = :chat_id
                """),
                {
                    "title": content,
                    "timestamp": timestamp,
                    "chat_id": chat_id
                }
            )
        else:
            conn.execute(
                text("""
                    UPDATE chats
                    SET updated_at = :timestamp
                    WHERE chat_id = :chat_id
                """),
                {
                    "timestamp": timestamp,
                    "chat_id": chat_id
                }
            )


def get_all_chats():
    """Return all chats, newest activity first."""
    create_chat_tables()

    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT
                    c.chat_id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    COUNT(m.id) AS message_count
                FROM chats c
                LEFT JOIN chat_messages m
                    ON c.chat_id = m.chat_id
                GROUP BY
                    c.chat_id,
                    c.title,
                    c.created_at,
                    c.updated_at
                ORDER BY c.updated_at DESC
            """)
        ).fetchall()

    return [
        dict(row._mapping)
        for row in rows
    ]


def get_chat_messages(chat_id):
    """
    Retrieve one chat and all its messages.

    Restores citations and chart_data from JSON.
    """

    create_chat_tables()

    with engine.connect() as conn:

        chat_row = conn.execute(
            text("""
                SELECT *
                FROM chats
                WHERE chat_id = :chat_id
            """),
            {"chat_id": chat_id}
        ).fetchone()

        if chat_row is None:
            return None

        message_rows = conn.execute(
            text("""
                SELECT *
                FROM chat_messages
                WHERE chat_id = :chat_id
                ORDER BY id ASC
            """),
            {"chat_id": chat_id}
        ).fetchall()

    messages = []

    for row in message_rows:
        message = dict(row._mapping)

        # Restore citations.
        try:
            message["citations"] = json.loads(
                message.get("citations") or "[]"
            )
        except (json.JSONDecodeError, TypeError):
            message["citations"] = []

        # Restore chart payload.
        try:
            raw_chart = message.get("chart_data")

            message["chart_data"] = (
                json.loads(raw_chart)
                if raw_chart
                else None
            )
        except (json.JSONDecodeError, TypeError):
            message["chart_data"] = None

        # Keep timestamp available to the frontend.
        message["timestamp"] = message.get("timestamp")

        messages.append(message)

    return {
        "chat": dict(chat_row._mapping),
        "messages": messages
    }


def delete_chat(chat_id):
    """Delete a chat and all its messages."""
    create_chat_tables()

    with engine.begin() as conn:

        # Explicit deletion also works with SQLite databases
        # where foreign-key cascading is not enabled.
        conn.execute(
            text("""
                DELETE FROM chat_messages
                WHERE chat_id = :chat_id
            """),
            {"chat_id": chat_id}
        )

        result = conn.execute(
            text("""
                DELETE FROM chats
                WHERE chat_id = :chat_id
            """),
            {"chat_id": chat_id}
        )

    return result.rowcount > 0
