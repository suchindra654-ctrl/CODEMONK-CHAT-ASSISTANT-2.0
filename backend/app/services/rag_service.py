
from app.services.vector_store import (
    search_version_aware_documents
)

from app.services.llm_client import get_llm


def answer_document_question(
    question: str,
    document_family: str
):
    """Generate a source-grounded answer using version-aware retrieval."""

    documents = search_version_aware_documents(
        query=question,
        document_family=document_family,
        top_k=5,
        include_older=False
    )
    if not documents:
        historical_documents = search_version_aware_documents(
            query=question,
            document_family=document_family,
            top_k=5,
            include_older=True
        )
        historical_documents = [
            document
            for document in historical_documents
            if document["metadata"].get("version_status") == "historical"
        ]
        historical_dates = [
            document["metadata"].get("document_date")
            for document in historical_documents
            if document["metadata"].get("document_date")
            not in (None, "", "unknown")
        ]
        latest_historical_date = max(historical_dates, default=None)
        documents = (
            [
                document for document in historical_documents
                if document["metadata"].get("document_date")
                == latest_historical_date
            ]
            if latest_historical_date
            else historical_documents
        )

    if not documents:
        return {
            "answer": "I could not find relevant information in the available documents.",
            "citations": [{
                "citation_id": "DOC-0",
                "source": "VoltKart document search",
                "query": question,
                "match_count": 0
            }]
        }

    evidence = []

    for index, document in enumerate(documents, start=1):
        metadata = document["metadata"]

        evidence.append(
            f"""
EVIDENCE {index}
Source: {metadata['source']}
Document Date: {metadata['document_date']}
Document Family: {metadata['document_family']}
Page: {metadata.get('page', 'unknown')}
Section: {metadata.get('section', 'unknown')}

Content:
{document['text']}
"""
        )

    context = "\n\n".join(evidence)

    prompt = f"""
You are VoltKart's document-based AI assistant.

Answer the user's question using ONLY the supplied evidence.

STRICT RULES:
1. Do not invent facts.
2. Do not use outside knowledge.
3. Prefer the latest document version supplied.
4. Prefer the latest version for facts it addresses. Use older or
   undated evidence only when the latest version does not answer the
   question, and identify it as historical or undated.
5. If versions conflict on a fact addressed by the latest version, use
   the latest value and note the older difference.
6. If evidence does not contain the answer, say so.
7. Include citation markers such as [1] in the answer.
8. Never invent a citation or source filename.

EVIDENCE:
{context}

USER QUESTION:
{question}

Return a clear, concise answer with citation markers.
"""

    response = get_llm().invoke(prompt)

    content = response.content

    if isinstance(content, list):
        answer = "\n".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
        )
    else:
        answer = str(content)

    historical_sources = [
        document for document in documents
        if document["metadata"].get("version_status") == "historical"
    ]
    for index, document in enumerate(historical_sources, start=1):
        metadata = document["metadata"]
        answer = (
            answer.rstrip()
            + "\n\n"
            + f"Historical source used: {metadata['source']} "
            + f"(document date: {metadata['document_date']}). "
            + f"[{index}]"
        )

    citations = []

    for index, document in enumerate(documents, start=1):
        metadata = document["metadata"]

        citations.append({
            "citation_id": index,
            "source": metadata["source"],
            "document_date": metadata["document_date"],
            "document_family": metadata["document_family"],
            "page": metadata.get("page"),
            "section": metadata.get("section"),
            "version_status": metadata.get("version_status", "undated"),
        })

    return {
        "answer": answer,
        "citations": citations
    }
