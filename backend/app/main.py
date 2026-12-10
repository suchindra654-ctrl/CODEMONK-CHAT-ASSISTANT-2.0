from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional, Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.llm_client import MissingAPIKeyError
from app.graph.workflow import app_graph
from app.api.upload import router as upload_router

from app.database.chat_models import create_chat_tables
from app.ingestion.csv_parser import CSV_DIR, load_csv_files
from app.ingestion.document_processor import DOCUMENT_DIR
from app.services.vector_store import index_documents
from app.services.chat_history import (
    create_chat,
    save_message,
    get_all_chats,
    get_chat_messages,
    delete_chat
)
from app.services.pdf_service import create_conversation_pdf
from app.services.sql_service import get_database_schema, get_database_relationships
from app.database.connection import engine
from sqlalchemy import inspect, text
import networkx as nx


def startup_event():
    create_chat_tables()

    if CSV_DIR.is_dir() and any(CSV_DIR.glob("*.csv")):
        load_csv_files()

    if (
        DOCUMENT_DIR.is_dir()
        and any(
            path.suffix.lower() in {".pdf", ".docx", ".txt"}
            for path in DOCUMENT_DIR.iterdir()
        )
    ):
        index_documents()


@asynccontextmanager
async def lifespan(_: FastAPI):
    startup_event()
    yield


app = FastAPI(
    title="VoltKart Multi-Source Chat Assistant",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(upload_router)


class ChatRequest(BaseModel):
    question: str
    chat_id: str


class ChatResponse(BaseModel):
    chat_id: str
    question: str
    answer: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    sql_query: str = ""
    chart: Optional[dict[str, Any]] = None
    timestamp: str


@app.get("/")
def root():
    return {
        "message": "VoltKart AI Assistant API is running"
    }


@app.get("/api/health")
def health():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/api/schema")
def schema_overview():
    """Expose the discovered data schema for the CODEMONK architecture demo."""
    schema = get_database_schema()
    inspector = inspect(engine)
    tables = []
    for table_name, columns in schema.items():
        quoted = '"' + table_name.replace('"', '""') + '"'
        with engine.connect() as connection:
            row_count = connection.execute(
                text(f"SELECT COUNT(*) FROM {quoted}")
            ).scalar_one()
        primary_keys = set(inspector.get_pk_constraint(table_name).get("constrained_columns") or [])
        tables.append({
            "name": table_name,
            "row_count": row_count,
            "columns": [
                {**column, "primary_key": column["name"] in primary_keys}
                for column in columns
            ],
        })
    graph = nx.MultiGraph()
    graph.add_nodes_from(table["name"] for table in tables)
    for relationship in get_database_relationships(schema):
        left, right = relationship.split(" = ", 1)
        left_table, key = left.split(".", 1)
        right_table, _ = right.split(".", 1)
        graph.add_edge(left_table, right_table, key=key)
    relationships = [
        {"from": left, "to": right, "key": data["key"]}
        for left, right, data in graph.edges(data=True)
    ]
    return {
        "database": "SQLite",
        "tables": tables,
        "relationships": relationships,
        "stats": {
            "table_count": len(tables),
            "column_count": sum(len(table["columns"]) for table in tables),
            "relationship_count": len(relationships),
            "row_count": sum(table["row_count"] for table in tables),
        },
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    question = request.question.strip()
    chat_id = request.chat_id.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty"
        )

    if not chat_id:
        raise HTTPException(
            status_code=400,
            detail="Chat ID cannot be empty"
        )

    try:
        create_chat(chat_id)

        # Load previous messages for this conversation only.
        previous_chat = get_chat_messages(chat_id)
        previous_messages = []

        if previous_chat:
            previous_messages = [
                {
                    "role": message["role"],
                    "content": message["content"]
                }
                for message in previous_chat["messages"]
            ]

        # Save the user's message.
        save_message(
            chat_id=chat_id,
            role="user",
            content=question
        )

        # Run the LangGraph workflow.
        result = app_graph.invoke({
            "question": question,
            "chat_id": chat_id,
            "chat_history": previous_messages
        })

        answer = result.get("answer", "I could not generate an answer.")
        citations = result.get("citations") or []
        sql_query = result.get("sql_query") or ""

        # This is the important chart-persistence field.
        chart_data = result.get("chart_data")

        # Save answer, citations and chart together.
        save_message(
            chat_id=chat_id,
            role="assistant",
            content=answer,
            citations=citations,
            chart_data=chart_data,
            sql_query=sql_query
        )

        return ChatResponse(
            chat_id=chat_id,
            question=question,
            answer=answer,
            citations=citations,
            sql_query=sql_query,
            chart=chart_data,
            timestamp=datetime.now(timezone.utc).isoformat()
        )

    except HTTPException:
        raise
    except MissingAPIKeyError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Chat processing failed: {str(exc)}"
        )


@app.get("/api/chats")
def list_chats():
    return {
        "chats": get_all_chats()
    }


@app.get("/api/chats/{chat_id}")
def read_chat(chat_id: str):
    chat_data = get_chat_messages(chat_id)

    if not chat_data:
        raise HTTPException(
            status_code=404,
            detail="Chat not found"
        )

    return chat_data


@app.delete("/api/chats/{chat_id}")
def remove_chat(chat_id: str):
    deleted = delete_chat(chat_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Chat not found"
        )

    return {
        "status": "deleted",
        "chat_id": chat_id
    }


@app.get("/api/chats/{chat_id}/export")
def export_chat_pdf(chat_id: str):
    chat_data = get_chat_messages(chat_id)

    if not chat_data:
        raise HTTPException(
            status_code=404,
            detail="Chat not found"
        )

    pdf_buffer = create_conversation_pdf(
        chat=chat_data["chat"],
        messages=chat_data["messages"]
    )

    pdf_buffer.seek(0)

    filename = f"VoltKart_Conversation_{chat_id}.pdf"

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
                f'attachment; filename="{filename}"'
        }
    )
