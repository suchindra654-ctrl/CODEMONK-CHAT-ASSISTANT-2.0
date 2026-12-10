
from pathlib import Path
import hashlib
import math
import re

import chromadb

from app.ingestion.document_processor import (
    process_documents,
    extract_document_units,
    identify_document_family,
    identify_document_version_family,
    extract_document_date,
    chunk_document_units,
)

from app.database.connection import PROJECT_ROOT


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

CHROMA_DIR = PROJECT_ROOT / "data" / "vector_store"
COLLECTION_NAME = "voltkart_documents"
EMBEDDING_DIMENSIONS = 2048
MAX_DOCUMENT_DISTANCE = 0.75

CHROMA_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# INITIALIZE CHROMADB
# --------------------------------------------------

embedding_model = None

client = chromadb.PersistentClient(
    path=str(CHROMA_DIR)
)

collection = client.get_or_create_collection(
    name=COLLECTION_NAME,
    metadata={"hnsw:space": "cosine"}
)


def get_embedding_model():
    global embedding_model

    if embedding_model is None:
        embedding_model = _LocalTextEmbedding()

    return embedding_model


class _LocalTextEmbedding:
    """Deterministic, offline lexical embeddings for Chroma retrieval."""

    _STOP_WORDS = {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
        "had", "has", "have", "he", "her", "his", "how", "i", "in", "is",
        "it", "its", "me", "of", "on", "or", "our", "she", "that", "the",
        "their", "them", "they", "this", "to", "was", "we", "were", "what",
        "when", "where", "which", "who", "will", "with", "you", "your",
    }

    def __call__(self, texts):
        vectors = []
        for text in texts:
            tokens = [
                token for token in re.findall(r"[a-z0-9]+", text.casefold())
                if token not in self._STOP_WORDS
            ]
            features = [(f"w:{token}", 1.0) for token in tokens]
            features.extend(
                (f"b:{left}_{right}", 0.65)
                for left, right in zip(tokens, tokens[1:])
            )
            for token in tokens:
                if len(token) >= 5:
                    features.extend(
                        (f"c:{token[index:index + 3]}", 0.15)
                        for index in range(len(token) - 2)
                    )

            vector = [0.0] * EMBEDDING_DIMENSIONS
            for feature, weight in features:
                digest = hashlib.blake2b(
                    feature.encode("utf-8"), digest_size=8
                ).digest()
                index = int.from_bytes(digest[:4], "little") % EMBEDDING_DIMENSIONS
                sign = 1.0 if digest[4] & 1 else -1.0
                vector[index] += sign * weight

            magnitude = math.sqrt(sum(value * value for value in vector))
            if magnitude:
                vector = [value / magnitude for value in vector]
            vectors.append(vector)
        return vectors


def _embed(texts):
    """Embed text with Chroma's function, while supporting test doubles."""
    model = get_embedding_model()
    if hasattr(model, "encode"):
        vectors = model.encode(texts, normalize_embeddings=True)
        return vectors.tolist() if hasattr(vectors, "tolist") else list(vectors)
    return model(texts)


# --------------------------------------------------
# INDEX ORIGINAL DOCUMENTS
# --------------------------------------------------

def index_documents():
    """Process and index original VoltKart documents."""

    documents = process_documents()

    if not documents:
        raise ValueError("No document chunks available to index")

    ids = []
    texts = []
    metadatas = []

    for item in documents:

        metadata = item["metadata"]

        source = metadata["source"]
        chunk_index = metadata["chunk_index"]

        document_id = f"{source}__chunk_{chunk_index}"

        ids.append(document_id)
        texts.append(item["text"])
        metadatas.append({
            **{
                key: value if value is not None else "unknown"
                for key, value in metadata.items()
            },
            "citation_schema_version": 3,
            "version_family": metadata["version_family"],
        })

    existing = collection.get(
        ids=ids,
        include=["documents", "metadatas"]
    )
    existing_by_id = {
        document_id: (document, metadata)
        for document_id, document, metadata in zip(
            existing["ids"],
            existing["documents"],
            existing["metadatas"]
        )
    }

    unchanged = len(existing_by_id) == len(ids) and all(
        existing_by_id[document_id][0] == document
        and existing_by_id[document_id][1] == metadata
        for document_id, document, metadata in zip(ids, texts, metadatas)
    )
    if unchanged:
        return {
            "indexed_chunks": 0,
            "collection_count": collection.count()
        }

    embeddings = _embed(texts)

    collection.upsert(
        ids=ids,
        documents=texts,
        metadatas=metadatas,
        embeddings=embeddings
    )

    expected_ids = set(ids)
    stale_ids = []
    for source in {item["metadata"]["source"] for item in documents}:
        source_items = collection.get(
            where={"source": source},
            include=["metadatas"]
        )
        stale_ids.extend(
            document_id
            for document_id in source_items["ids"]
            if document_id.startswith(f"{source}__chunk_")
            and document_id not in expected_ids
        )
    if stale_ids:
        collection.delete(ids=stale_ids)

    return {
        "indexed_chunks": len(ids),
        "collection_count": collection.count()
    }


# --------------------------------------------------
# INDEX NEWLY UPLOADED DOCUMENTS
# --------------------------------------------------

def index_uploaded_document(
    file_path: Path,
    original_filename: str,
    document_key: str | None = None
):
    """
    Extract, chunk, embed and index an uploaded document.
    """

    units = extract_document_units(file_path)
    content = "\n".join(unit["text"] for unit in units)

    if not content.strip():
        raise ValueError(
            f"No text could be extracted from {original_filename}"
        )

    family = identify_document_family(original_filename)

    document_date = extract_document_date(
        original_filename,
        content
    )

    chunks = chunk_document_units(units)

    if not chunks:
        raise ValueError("No document chunks were generated")

    document_key = f"uploaded:{document_key or original_filename}"
    existing = collection.get(
        where={"document_key": document_key},
        include=["metadatas"]
    )
    old_ids = existing["ids"]

    ids = []
    metadatas = []

    texts = []
    for index, chunk in enumerate(chunks):

        document_id = (
            f"{document_key}__chunk_{index}"
        )

        ids.append(document_id)
        texts.append(chunk["text"])

        metadatas.append({
            "source": original_filename,
            "document_key": document_key,
            "document_family": family,
            "document_date": document_date or "unknown",
            "chunk_index": index,
            "total_chunks": len(chunks),
            "file_type": file_path.suffix.lower(),
            "page": chunk["page"] if chunk["page"] is not None else "unknown",
            "section": chunk["section"] or "unknown",
            "citation_schema_version": 3,
            "version_family": identify_document_version_family(
                original_filename
            ),
        })

    embeddings = _embed(texts)

    collection.upsert(
        ids=ids,
        documents=texts,
        metadatas=metadatas,
        embeddings=embeddings
    )

    stale_ids = set(old_ids) - set(ids)
    if stale_ids:
        collection.delete(ids=sorted(stale_ids))

    return {
        "source": original_filename,
        "document_family": family,
        "document_date": document_date,
        "indexed_chunks": len(chunks),
        "collection_count": collection.count()
    }


# --------------------------------------------------
# GENERAL DOCUMENT SEARCH
# --------------------------------------------------

def search_documents(query: str, top_k: int = 5):
    """Find relevant chunks, preferring the latest matching version."""

    if not query.strip():
        raise ValueError("Search query cannot be empty")
    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    total = collection.count()

    if total == 0:
        return []

    all_metadata = collection.get(
        include=["metadatas"]
    )["metadatas"]
    latest_dates = {}
    for metadata in all_metadata:
        family = (
            metadata.get("version_family")
            or (
                metadata.get("document_family")
                if metadata.get("document_family") != "other"
                else identify_document_version_family(
                    metadata.get("source", "")
                )
            )
        )
        document_date = metadata.get("document_date")
        if document_date not in (None, "", "unknown"):
            latest_dates[family] = max(
                latest_dates.get(family, document_date),
                document_date
            )

    query_embedding = _embed([query])

    results = collection.query(
        query_embeddings=query_embedding,
        n_results=total,
        include=[
            "documents",
            "metadatas",
            "distances"
        ]
    )

    grouped_matches = {}

    for i in range(len(results["ids"][0])):
        distance = results["distances"][0][i]
        if distance > MAX_DOCUMENT_DISTANCE:
            continue

        metadata = results["metadatas"][0][i]
        family = (
            metadata.get("version_family")
            or (
                metadata.get("document_family")
                if metadata.get("document_family") != "other"
                else identify_document_version_family(
                    metadata.get("source", "")
                )
            )
        )
        document_date = metadata.get("document_date")
        latest_date = latest_dates.get(family)
        version_status = (
            "latest"
            if latest_date and document_date == latest_date
            else "historical"
            if latest_date and document_date not in (None, "", "unknown")
            else "undated"
        )
        grouped_matches.setdefault(family, []).append({
            "id": results["ids"][0][i],
            "text": results["documents"][0][i],
            "metadata": {
                **metadata,
                "version_family": family,
                "version_status": version_status
            },
            "distance": distance
        })

    matches = []
    for family, family_matches in grouped_matches.items():
        latest_date = latest_dates.get(family)
        if latest_date:
            latest_matches = [
                item for item in family_matches
                if item["metadata"].get("document_date") == latest_date
            ]
            if latest_matches:
                matches.extend(latest_matches[:top_k])
                continue

            dated_matches = [
                item for item in family_matches
                if item["metadata"].get("document_date")
                not in (None, "", "unknown")
            ]
            fallback_date = max(
                (
                    item["metadata"]["document_date"]
                    for item in dated_matches
                ),
                default=None
            )
            if fallback_date:
                matches.extend([
                    item for item in dated_matches
                    if item["metadata"].get("document_date") == fallback_date
                ][:top_k])
            else:
                matches.extend([
                    item for item in family_matches
                    if item["metadata"].get("document_date")
                    in (None, "", "unknown")
                ][:top_k])
        else:
            matches.extend(family_matches[:top_k])

    matches.sort(key=lambda item: item["distance"])
    return matches[:top_k]


# --------------------------------------------------
# VERSION-AWARE DOCUMENT SEARCH
# --------------------------------------------------

def search_version_aware_documents(
    query: str,
    document_family: str,
    top_k: int = 5,
    include_older: bool = False
):
    """
    Search documents belonging to a particular family.

    By default, return only chunks from the latest version.
    Historical retrieval can include older versions.
    """

    if not query.strip():
        raise ValueError("Search query cannot be empty")
    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    family_docs = collection.get(
        where={"document_family": document_family},
        include=["metadatas"]
    )

    if not family_docs["ids"]:
        return []

    all_metadata = family_docs["metadatas"]

    valid_dates = [
        metadata.get("document_date")
        for metadata in all_metadata
        if metadata.get("document_date")
        and metadata.get("document_date") != "unknown"
    ]

    latest_date = max(valid_dates) if valid_dates else None

    query_embedding = _embed([query])

    result = collection.query(
        query_embeddings=query_embedding,
        n_results=len(family_docs["ids"]),
        where={"document_family": document_family},
        include=[
            "documents",
            "metadatas",
            "distances"
        ]
    )

    matches = []

    for i, metadata in enumerate(result["metadatas"][0]):

        document_date = metadata.get("document_date")

        if not include_older and latest_date:
            if document_date != latest_date:
                continue

        distance = result["distances"][0][i]
        if distance > MAX_DOCUMENT_DISTANCE:
            continue

        matches.append({
            "id": result["ids"][0][i],
            "text": result["documents"][0][i],
            "metadata": {
                **metadata,
                "version_status": (
                    "latest"
                    if latest_date and document_date == latest_date
                    else "historical"
                    if latest_date and document_date not in (None, "", "unknown")
                    else "undated"
                )
            },
            "distance": distance
        })

    matches.sort(
        key=lambda item: item["distance"]
    )

    if not include_older or not latest_date:
        return matches[:top_k]

    latest_matches = [
        item for item in matches
        if item["metadata"].get("document_date") == latest_date
    ][:top_k]
    historical_matches = [
        item for item in matches
        if item["metadata"].get("document_date") != latest_date
    ][:top_k]
    return latest_matches + historical_matches
