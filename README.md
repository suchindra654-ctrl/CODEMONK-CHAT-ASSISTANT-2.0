# CODEMONK 2.0 — VoltKart Demo

Universal Database Intelligence Assistant demo, applied to the bundled VoltKart sample workspace.

The frontend includes a local demo mode for the bundled 2025 store revenue and manager question, the top-returned products question, monthly channel trends, and a top-customer follow-up. For uploaded files and persistent conversations, run the backend. In the development setup below, Vite starts the backend automatically when a backend virtual environment is present and proxies `/api` requests to it.

Conversation PDF export works in local demo mode and includes messages, timestamps, citations, and generated SQL.

The CODEMONK dashboard surfaces the requested architecture, discovered schema, table profiles, and relationship graph. `GET /api/schema` exposes table columns and row counts and builds relationship edges with NetworkX. The assistant keeps the existing React chat, FastAPI routes, LangGraph workflow, LangChain + Gemini reasoning, SQLAlchemy connections, SQLGlot validation, Pandas profiling, uploads, citations, and read-only SQL execution.

## Setup from a clone

```powershell
git clone <repository-url> voltkart-ai-assistant
Set-Location voltkart-ai-assistant

python -m venv backend\.venv
backend\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

Set `GOOGLE_API_KEY` in `backend\.env` for natural-language chat. Start the frontend:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open the Vite URL shown in the terminal, usually `http://localhost:5173`. To run the API separately, set `CODEMONK_AUTO_BACKEND=false` before starting Vite and run Uvicorn from `backend` on port 8000. Set `VITE_API_BASE_URL` when the deployed API is not served by the same origin.
Python 3.10+ and Node.js/npm are required. On startup, missing SQLite tables
are populated from `data\source`, and bundled documents are indexed or
refreshed when their citation metadata changes. Without a Gemini key, health
checks and bundled database charts remain available; LLM-backed requests return
HTTP 503.

## Architecture

```mermaid
flowchart LR
    U[User] --> UI[React UI]
    UI --> API[FastAPI]
    API --> WF[LangGraph workflow]
    WF --> LLM[Gemini]
    WF --> SQL[Read-only SQL service]
    WF --> RAG[Document retrieval]
    UP[File upload] --> API
    SQL --> DB[(SQLite: bundled and uploaded CSV tables)]
    RAG --> VS[(Chroma: indexed document chunks)]
    API --> HISTORY[(SQLite: chats, citations, charts, upload list)]
    API --> PDF[Conversation PDF export]
```

Uploaded CSV schemas are inspected at query time. Document chunks retain
source, version date, and PDF page or DOCX/TXT section metadata. SQL execution
uses SQLite's connection-level `query_only` guard.

## Requirement mapping

| Requirement | Implementation |
|---|---|
| Chat UI | React Markdown renders complete responses, tables, and code. Responses are not streamed. |
| File upload | CSV/PDF/DOCX/TXT upload; successful upload history persists and reloads in the UI. |
| Related-table questions | Live schema and shared-ID join hints inform SQL generation. SQL-only answers display exact query results instead of having the answer model recalculate them. |
| Dated documents | Latest relevant version is selected first; historical versions are fallback evidence and are identified in citations. |
| Citations | Generated prose is checked for citation markers and unsupported numeric values. SQL results include a source marker per row; the UI and PDF expose source details and SQL. |
| Conversation memory | Messages and per-chat history persist in SQLite and are passed to the workflow for follow-ups. |
| Chat export | PDF export includes messages, timestamps, citations, SQL, and chart renderings. |
| Multiple chats | Chats can be created, listed, reopened, and deleted independently. |
| Charts | Inline bar, line, and pie charts are generated from SQL results with titles, axis labels where applicable, and SQL citations. |

Web search is not implemented; no web-search state is exported.

## Evaluation exports

`evaluation/` contains sample conversation PDFs created with the same exporter
used by the app. The table example checks exact joined revenue and a follow-up
question, and includes the rendered chart and SQL citations. The document
example compares three dated policy versions and cites each source location.
See [evaluation/README.md](evaluation/README.md) for expected values and scope.

## Known limitations and next improvements

- LLM-generated SQL can still misunderstand a natural-language request or infer an inappropriate relationship. The database result is exact for the displayed SQL, but that does not mathematically prove the query matches the user's intent. Review the displayed query, especially for unfamiliar uploaded schemas.
- Version fallback uses indexed document-family dates and lexical relevance. A latest-version passage phrased with different words can be missed; evaluate retrieval with the target document corpus.
- Citation validation checks marker presence and numeric support, not full semantic entailment between every claim and its cited passage. A future improvement is a claim-level verifier with deterministic rejection on unsupported claims.
- Scanned PDFs require OCR, which is not included.
- The exported examples are deterministic reference conversations, not transcripts of live Gemini runs. Add automated end-to-end cases for paraphrased questions and adversarial document versions.
- Scanned PDFs require OCR, which is not included.

## Verify

```powershell
python -m pytest tests -q
Set-Location frontend
npm run lint
npm run build
```

Document retrieval uses deterministic, offline lexical embeddings with token,
phrase, and character n-gram features, so first startup does not download a
model. It is less capable of matching synonyms than a semantic embedding model.
Uploaded files, the local SQLite database, the vector index, virtual
environments, and frontend build outputs are runtime data and are intentionally
excluded from source archives.
