from sqlalchemy import text

from app.database.connection import engine
from app.database.chat_models import create_chat_tables


def save_uploaded_file(upload):
    create_chat_tables()
    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO uploaded_files (
                    stored_filename,
                    original_filename,
                    file_type,
                    size_bytes,
                    uploaded_at,
                    database_table,
                    rows_imported,
                    document_family,
                    document_date,
                    indexed_chunks
                )
                VALUES (
                    :stored_filename,
                    :original_filename,
                    :file_type,
                    :size_bytes,
                    :uploaded_at,
                    :database_table,
                    :rows_imported,
                    :document_family,
                    :document_date,
                    :indexed_chunks
                )
            """),
            {
                "stored_filename": upload["stored_filename"],
                "original_filename": upload["original_filename"],
                "file_type": upload["file_type"],
                "size_bytes": upload["size_bytes"],
                "uploaded_at": upload["uploaded_at"],
                "database_table": upload.get("database_table"),
                "rows_imported": upload.get("rows_imported"),
                "document_family": upload.get("document_family"),
                "document_date": upload.get("document_date"),
                "indexed_chunks": upload.get("indexed_chunks")
            }
        )


def get_uploaded_files():
    create_chat_tables()
    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT
                    stored_filename,
                    original_filename,
                    file_type,
                    size_bytes,
                    uploaded_at,
                    database_table,
                    rows_imported,
                    document_family,
                    document_date,
                    indexed_chunks
                FROM uploaded_files
                ORDER BY uploaded_at DESC
            """)
        ).fetchall()

    return [dict(row._mapping) for row in rows]
