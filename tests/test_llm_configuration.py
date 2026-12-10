import pytest
from sqlalchemy import create_engine, inspect

from app.config import settings
from app.services import llm_client


def test_backend_can_start_without_an_api_key(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", None)
    llm_client.get_llm.cache_clear()

    with pytest.raises(llm_client.MissingAPIKeyError, match="GOOGLE_API_KEY"):
        llm_client.get_llm()

    llm_client.get_llm.cache_clear()


def test_chat_request_without_api_key_returns_service_unavailable(monkeypatch):
    from fastapi import HTTPException

    from app import main

    monkeypatch.setattr(main, "create_chat", lambda chat_id: None)
    monkeypatch.setattr(main, "get_chat_messages", lambda chat_id: None)
    monkeypatch.setattr(main, "save_message", lambda **kwargs: None)
    monkeypatch.setattr(
        main.app_graph,
        "invoke",
        lambda state: (_ for _ in ()).throw(
            llm_client.MissingAPIKeyError("GOOGLE_API_KEY is missing")
        )
    )

    with pytest.raises(HTTPException) as error:
        main.chat(main.ChatRequest(
            question="Explain a product policy",
            chat_id="demo-chat"
        ))

    assert error.value.status_code == 503
    assert "GOOGLE_API_KEY" in error.value.detail


def test_fresh_startup_creates_database_tables_and_missing_vector_index(
    tmp_path,
    monkeypatch
):
    from app import main
    from app.database import chat_models
    from app.ingestion import csv_parser

    database_path = tmp_path / "fresh.db"
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    csv_dir = tmp_path / "tables"
    csv_dir.mkdir()
    (csv_dir / "customers.csv").write_text(
        "customer_id,full_name\nC1,Demo Customer\n"
    )
    document_dir = tmp_path / "documents"
    document_dir.mkdir()
    (document_dir / "policy.txt").write_text("Demo policy content.")

    monkeypatch.setattr(settings, "GOOGLE_API_KEY", None)
    monkeypatch.setattr(chat_models, "engine", engine)
    monkeypatch.setattr(csv_parser, "engine", engine)
    monkeypatch.setattr(csv_parser, "CSV_DIR", csv_dir)
    monkeypatch.setattr(main, "CSV_DIR", csv_dir)
    monkeypatch.setattr(main, "DOCUMENT_DIR", document_dir)
    indexed = []
    monkeypatch.setattr(main, "index_documents", lambda: indexed.append(True))

    main.startup_event()

    assert {
        "chats",
        "chat_messages",
        "customers",
        "uploaded_files",
    }.issubset(
        set(inspect(engine).get_table_names())
    )
    assert indexed == [True]
    engine.dispose()


def test_switching_chats_does_not_mix_follow_up_history(monkeypatch):
    from app import main

    histories = {
        "chat-a": {
            "messages": [
                {"role": "user", "content": "Question from A"},
                {"role": "assistant", "content": "Answer from A"}
            ]
        },
        "chat-b": {"messages": []}
    }
    received_histories = []
    monkeypatch.setattr(main, "create_chat", lambda chat_id: None)
    monkeypatch.setattr(
        main,
        "get_chat_messages",
        lambda chat_id: histories.get(chat_id)
    )
    monkeypatch.setattr(main, "save_message", lambda **kwargs: None)

    def invoke(state):
        received_histories.append(state["chat_history"])
        return {"answer": "Demo response", "citations": []}

    monkeypatch.setattr(main.app_graph, "invoke", invoke)

    main.chat(main.ChatRequest(question="Follow-up A", chat_id="chat-a"))
    main.chat(main.ChatRequest(question="Question B", chat_id="chat-b"))

    assert received_histories == [
        histories["chat-a"]["messages"],
        []
    ]


def test_reading_empty_chat_returns_not_found(monkeypatch):
    from fastapi import HTTPException

    from app import main

    monkeypatch.setattr(main, "get_chat_messages", lambda chat_id: None)

    with pytest.raises(HTTPException) as error:
        main.read_chat("missing-chat")

    assert error.value.status_code == 404
