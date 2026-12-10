import pytest

from app.services import vector_store


class FakeCollection:
    def __init__(self, rows=None):
        self.rows = rows or {}
        self.deleted = []

    def count(self):
        return len(self.rows)

    def get(self, where=None, include=None):
        rows = self._matching(where)
        return {
            "ids": [item_id for item_id, _ in rows],
            "metadatas": [item["metadata"] for _, item in rows]
        }

    def query(self, where=None, n_results=None, **kwargs):
        rows = self._matching(where)[:n_results]
        return {
            "ids": [[item_id for item_id, _ in rows]],
            "documents": [[item["text"] for _, item in rows]],
            "metadatas": [[item["metadata"] for _, item in rows]],
            "distances": [[item["distance"] for _, item in rows]]
        }

    def upsert(self, ids, documents, metadatas, embeddings):
        for item_id, document, metadata in zip(ids, documents, metadatas):
            self.rows[item_id] = {
                "text": document,
                "metadata": metadata,
                "distance": 0.1
            }

    def delete(self, ids):
        self.deleted.extend(ids)
        for item_id in ids:
            self.rows.pop(item_id, None)

    def _matching(self, where):
        rows = list(self.rows.items())
        if where:
            rows = [
                (item_id, item)
                for item_id, item in rows
                if all(item["metadata"].get(key) == value
                       for key, value in where.items())
            ]
        return sorted(rows, key=lambda row: row[1]["distance"])


class FakeEmbeddingModel:
    def encode(self, texts, normalize_embeddings=True):
        return EmbeddingVectors([[0.1, 0.2] for _ in texts])


class EmbeddingVectors(list):
    def tolist(self):
        return list(self)


def make_row(text, source, date, distance):
    return {
        "text": text,
        "metadata": {
            "source": source,
            "document_family": "return_policy",
            "document_date": date
        },
        "distance": distance
    }


def test_empty_collection_returns_no_documents(monkeypatch):
    collection = FakeCollection()
    monkeypatch.setattr(vector_store, "collection", collection)

    assert vector_store.search_documents("unrelated question") == []
    assert vector_store.search_version_aware_documents(
        "old policy details",
        "return_policy"
    ) == []


def test_unrelated_matches_above_distance_limit_are_not_returned(monkeypatch):
    collection = FakeCollection({
        "unrelated": make_row(
            "Unrelated company document",
            "job-description.txt",
            "2025-01-01",
            0.82
        ),
        "relevant": make_row(
            "Return policy detail",
            "return-policy.txt",
            "2025-09-01",
            0.61
        )
    })
    monkeypatch.setattr(vector_store, "collection", collection)
    monkeypatch.setattr(vector_store, "embedding_model", FakeEmbeddingModel())

    general = vector_store.search_documents("return policy")
    versioned = vector_store.search_version_aware_documents(
        "return policy",
        "return_policy"
    )

    assert [item["id"] for item in general] == ["relevant"]
    assert [item["id"] for item in versioned] == ["relevant"]


def test_general_search_prefers_latest_dated_family_and_falls_back_to_old(
    monkeypatch
):
    collection = FakeCollection({
        "old": {
            **make_row("Old document fact", "policy-2024.txt", "2024-01-01", 0.1),
            "metadata": {
                **make_row("Old document fact", "policy-2024.txt", "2024-01-01", 0.1)["metadata"],
                "document_family": "other",
            }
        },
        "latest": {
            **make_row("Latest document fact", "policy-2025.txt", "2025-01-01", 0.2),
            "metadata": {
                **make_row("Latest document fact", "policy-2025.txt", "2025-01-01", 0.2)["metadata"],
                "document_family": "other",
            }
        }
    })
    monkeypatch.setattr(vector_store, "collection", collection)
    monkeypatch.setattr(vector_store, "embedding_model", FakeEmbeddingModel())

    latest = vector_store.search_documents("policy fact")
    assert [item["id"] for item in latest] == ["latest"]
    assert latest[0]["metadata"]["version_status"] == "latest"

    collection.rows["latest"]["distance"] = 0.9
    fallback = vector_store.search_documents("policy fact")
    assert [item["id"] for item in fallback] == ["old"]
    assert fallback[0]["metadata"]["version_status"] == "historical"


def test_version_aware_retrieval_returns_latest_and_keeps_same_date_conflicts(
    monkeypatch
):
    collection = FakeCollection({
        "old": make_row("Old return period", "policy-2024.txt", "2024-04-01", 0.1),
        "new-a": make_row("New return period A", "policy-a-2025.txt", "2025-09-01", 0.2),
        "new-b": make_row("New return period B", "policy-b-2025.txt", "2025-09-01", 0.3)
    })
    monkeypatch.setattr(vector_store, "collection", collection)
    monkeypatch.setattr(vector_store, "embedding_model", FakeEmbeddingModel())

    latest = vector_store.search_version_aware_documents(
        "return period",
        "return_policy"
    )
    all_versions = vector_store.search_version_aware_documents(
        "return period",
        "return_policy",
        include_older=True
    )

    assert {item["id"] for item in latest} == {"new-a", "new-b"}
    assert {item["id"] for item in all_versions} == {
        "old", "new-a", "new-b"
    }
    assert next(
        item["metadata"]["version_status"]
        for item in all_versions
        if item["id"] == "old"
    ) == "historical"


def test_duplicate_upload_replaces_stale_chunks_only_after_embedding(
    tmp_path,
    monkeypatch
):
    file_path = tmp_path / "policy.txt"
    file_path.write_text("updated policy")
    document_key = "uploaded:policy.txt"
    collection = FakeCollection({
        f"{document_key}__chunk_0": {
            "text": "old chunk 0",
            "metadata": {
                "source": "policy.txt",
                "document_key": document_key
            },
            "distance": 0.1
        },
        f"{document_key}__chunk_1": {
            "text": "old chunk 1",
            "metadata": {
                "source": "policy.txt",
                "document_key": document_key
            },
            "distance": 0.2
        }
    })
    monkeypatch.setattr(vector_store, "collection", collection)
    monkeypatch.setattr(vector_store, "embedding_model", FakeEmbeddingModel())
    monkeypatch.setattr(
        vector_store,
        "extract_document_units",
        lambda path: [{
            "text": path.read_text(),
            "page": None,
            "section": "Paragraph 1",
        }]
    )

    result = vector_store.index_uploaded_document(
        file_path,
        "policy.txt"
    )

    assert result["indexed_chunks"] == 1
    assert result["document_date"] is None
    assert set(collection.rows) == {f"{document_key}__chunk_0"}
    assert collection.deleted == [f"{document_key}__chunk_1"]
    metadata = collection.rows[f"{document_key}__chunk_0"]["metadata"]
    assert metadata["section"] == "Paragraph 1"
    assert metadata["citation_schema_version"] == 3


def test_failed_embedding_does_not_remove_existing_upload(
    tmp_path,
    monkeypatch
):
    class BrokenEmbeddingModel:
        def encode(self, *args, **kwargs):
            raise RuntimeError("embedding unavailable")

    file_path = tmp_path / "policy.txt"
    file_path.write_text("updated policy")
    document_key = "uploaded:policy.txt"
    collection = FakeCollection({
        f"{document_key}__chunk_0": {
            "text": "existing policy",
            "metadata": {
                "source": "policy.txt",
                "document_key": document_key
            },
            "distance": 0.1
        }
    })
    monkeypatch.setattr(vector_store, "collection", collection)
    monkeypatch.setattr(vector_store, "embedding_model", BrokenEmbeddingModel())
    monkeypatch.setattr(
        vector_store,
        "extract_document_units",
        lambda path: [{
            "text": path.read_text(),
            "page": None,
            "section": "Paragraph 1",
        }]
    )

    with pytest.raises(RuntimeError, match="embedding unavailable"):
        vector_store.index_uploaded_document(file_path, "policy.txt")

    assert set(collection.rows) == {f"{document_key}__chunk_0"}
    assert collection.deleted == []
