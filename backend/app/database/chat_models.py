from sqlalchemy import text
from app.database.connection import engine


def create_chat_tables():
    """Create chat, message, and uploaded-file history tables."""

    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS chats (
                chat_id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New Chat',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                citations TEXT DEFAULT '[]',
                chart_data TEXT DEFAULT NULL,
                sql_query TEXT DEFAULT NULL,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (chat_id)
                    REFERENCES chats(chat_id)
                    ON DELETE CASCADE
            )
        """))

        # Migrate an existing database without deleting chat history.
        columns = conn.execute(
            text("PRAGMA table_info(chat_messages)")
        ).fetchall()

        column_names = [column[1] for column in columns]

        if "chart_data" not in column_names:
            conn.execute(text("""
                ALTER TABLE chat_messages
                ADD COLUMN chart_data TEXT DEFAULT NULL
            """))

        if "timestamp" not in column_names:
            conn.execute(text("""
                ALTER TABLE chat_messages
                ADD COLUMN timestamp TEXT
            """))
            conn.execute(text("""
                UPDATE chat_messages
                SET timestamp = created_at
                WHERE timestamp IS NULL
            """))

        if "sql_query" not in column_names:
            conn.execute(text("""
                ALTER TABLE chat_messages
                ADD COLUMN sql_query TEXT DEFAULT NULL
            """))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS uploaded_files (
                stored_filename TEXT PRIMARY KEY,
                original_filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                uploaded_at TEXT NOT NULL,
                database_table TEXT,
                rows_imported INTEGER,
                document_family TEXT,
                document_date TEXT,
                indexed_chunks INTEGER
            )
        """))

        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_messages_chat_id
            ON chat_messages(chat_id)
        """))