import asyncio
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine, text

from app.api import upload
from app.database import chat_models
from app.services import upload_history


def call_upload(filename, content):
    uploaded_file = UploadFile(
        filename=filename,
        file=BytesIO(content)
    )
    return asyncio.run(upload.upload_file(uploaded_file))


@pytest.fixture
def upload_environment(tmp_path, monkeypatch):
    engine = create_engine("sqlite://")
    monkeypatch.setattr(upload, "engine", engine)
    monkeypatch.setattr(chat_models, "engine", engine)
    monkeypatch.setattr(upload_history, "engine", engine)
    monkeypatch.setattr(upload, "UPLOAD_DIR", tmp_path)
    yield engine, tmp_path
    engine.dispose()


def test_reupload_replaces_existing_table_without_filename_collision(
    upload_environment
):
    engine, upload_dir = upload_environment

    first = call_upload(
        "customers.csv",
        b"customer_id,full_name\nC1,First\n"
    )
    second = call_upload(
        "customers.csv",
        b"customer_id,full_name\nC2,Second\n"
    )

    assert first["database_table"] == second["database_table"] == "customers"
    assert first["stored_filename"] != second["stored_filename"]
    assert len(list(upload_dir.iterdir())) == 2
    upload_list = upload.list_uploaded_files()["uploads"]
    assert [item["original_filename"] for item in upload_list] == [
        "customers.csv",
        "customers.csv",
    ]
    assert {item["database_table"] for item in upload_list} == {"customers"}

    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT customer_id, full_name FROM customers")
        ).all() == [("C2", "Second")]


@pytest.mark.parametrize(
    ("filename", "content", "status_code", "message"),
    [
        ("customers.csv", b"", 400, "empty"),
        ("customers.csv", b"full_name\nNo key\n", 400, "join columns"),
        ("data.exe", b"payload", 400, "supported")
    ]
)
def test_invalid_uploads_are_rejected_without_leaving_files(
    upload_environment,
    filename,
    content,
    status_code,
    message
):
    _, upload_dir = upload_environment

    with pytest.raises(HTTPException) as error:
        call_upload(filename, content)

    assert error.value.status_code == status_code
    assert message in error.value.detail.lower()
    assert list(upload_dir.iterdir()) == []


def test_empty_or_scanned_document_is_reported_as_bad_request(
    upload_environment,
    monkeypatch
):
    _, upload_dir = upload_environment

    def no_text(*args, **kwargs):
        raise ValueError("No text could be extracted from policy.pdf")

    monkeypatch.setattr(upload, "index_uploaded_document", no_text)

    with pytest.raises(HTTPException) as error:
        call_upload("policy.pdf", b"non-empty file with no extractable text")

    assert error.value.status_code == 400
    assert "no text" in error.value.detail.lower()
    assert list(upload_dir.iterdir()) == []
