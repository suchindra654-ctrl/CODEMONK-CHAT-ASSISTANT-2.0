
import json
import re
from decimal import Decimal, InvalidOperation

import pandas as pd
from sqlalchemy.exc import SQLAlchemyError
from langgraph.graph import StateGraph, END

from app.graph.state import ChatState

from app.services.vector_store import (
    search_version_aware_documents,
    search_documents
)

from app.services.sql_service import (
    execute_sql_query,
    format_database_schema,
    get_database_relationships,
    get_database_schema,
)
from app.services.chart_service import get_chart_data
from app.services.llm_client import get_llm


# --------------------------------------------------
# GEMINI INITIALIZATION
# --------------------------------------------------

# --------------------------------------------------
# HELPER: EXTRACT GEMINI RESPONSE
# --------------------------------------------------

def get_response_text(response):

    content = response.content

    if isinstance(content, list):

        content = "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
        )

    return str(content).strip()


# --------------------------------------------------
# HELPER: FORMAT CHAT HISTORY
# --------------------------------------------------

def get_history_text(state):

    history = state.get("chat_history", [])

    if not history:
        return "No previous conversation."

    formatted = []

    for message in history[-10:]:

        role = message.get("role", "unknown")
        content = message.get("content", "")

        formatted.append(
            f"{role.upper()}: {content}"
        )

    return "\n".join(formatted)


# --------------------------------------------------
# HELPER: CHECK UNRESOLVED REFERENCES
# --------------------------------------------------

def has_unresolved_reference(question):

    patterns = [
        r"\bit\b",
        r"\bits\b",
        r"\bthey\b",
        r"\bthem\b",
        r"\btheir\b",
        r"\bthere\b",
        r"\bthat\b",
        r"\bthose\b",
        r"\bthis\b",
        r"\bthe former\b",
        r"\bthe latter\b",
        r"\bthat one\b",
        r"\bthe same one\b"
    ]

    return any(
        re.search(pattern, question, re.IGNORECASE)
        for pattern in patterns
    )


# --------------------------------------------------
# CHART INTENT DETECTION
# --------------------------------------------------


def detect_chart_type(question: str):

    q = question.lower().strip()

    if not re.search(
        r"\b(chart|graph|plot|visualize|visualise|draw)\b",
        q
    ):
        return None

    revenue_subject = (
        "revenue" in q
        and any(word in q for word in [
            "product category",
            "product categories",
            "category",
            "categories"
        ])
    )

    smartphone_subject = (
        "smartphone" in q
        and any(word in q for word in [
            "month",
            "monthly",
            "per month"
        ])
        and any(word in q for word in [
            "units sold",
            "sales"
        ])
    )

    requested_types = list(dict.fromkeys(re.findall(
        r"\b(bar|line|pie|scatter|area|histogram|heatmap|radar|bubble|waterfall|box)\b",
        q
    )))
    if len(requested_types) > 1:
        return "unsupported"
    if requested_types:
        chart_type = requested_types[0]
        return chart_type if chart_type in {"bar", "line", "pie"} else "unsupported"

    if smartphone_subject:
        return "line"

    if revenue_subject:
        return "bar"

    return "auto"



# --------------------------------------------------
# CHART NODE
# --------------------------------------------------

def chart_node(state: ChatState):

    if state.get("chart_type") == "unsupported":
        return {
            "chart_error": (
                "Supported chart types are bar, line, and pie."
            )
        }

    question = state.get(
        "resolved_question",
        state["question"]
    )
    try:
        chart = get_chart_data(
            state["chart_type"],
            question=question
        )
    except (ValueError, SQLAlchemyError, pd.errors.DatabaseError) as exc:
        return {
            "chart_error": f"I couldn't create that chart: {exc}"
        }

    return {
        "chart_data": chart,
        "sql_query": chart["sql_query"],
        "sql_tables": chart["tables"],
        "sql_results": chart["data"],
    }


# --------------------------------------------------
# NODE 1: QUESTION ROUTER + MEMORY RESOLUTION
# --------------------------------------------------

def router_node(state: ChatState):

    question = state["question"]

    # Check chart request before calling Gemini
    detected_chart = detect_chart_type(question)

    if detected_chart:

        return {
            "resolved_question": question,
            "route": "chart",
            "chart_type": detected_chart,
            "document_family": "other",
            "clarification_required": False,
        }

    history = state.get(
        "chat_history",
        []
    )

    history_text = get_history_text(state)
    live_schema = format_database_schema()

    # --------------------------------------------------
    # NO HISTORY + UNRESOLVED REFERENCE
    # --------------------------------------------------

    if (
        not history
        and has_unresolved_reference(question)
    ):

        return {
            "resolved_question": question,
            "route": "document",
            "document_family": "other",
            "clarification_required": True
        }

    prompt = f"""
You are the question router for the VoltKart AI assistant.

Your job is to understand the current question using
the previous conversation.

CONVERSATION HISTORY:
{history_text}

CURRENT QUESTION:
{question}

LIVE DATABASE SCHEMA:
{live_schema}

TASKS:

1. Resolve references such as:
   - it
   - its
   - they
   - them
   - that store
   - that product
   - there
   - the previous result

2. Convert follow-up questions into standalone questions.

3. Identify whether the question needs:
   - SQL
   - Documents
   - Both SQL and documents

4. If the reference cannot be resolved from the conversation,
   set clarification_required to true.

5. Never guess the meaning of an unresolved reference.

6. Never use unrelated documents to guess context.

ROUTES:

- sql: questions answerable from any table in the live database schema
- document: policies, warranty, job descriptions, notices
- hybrid: questions requiring both sources

DOCUMENT FAMILIES:

- return_policy
- warranty_terms
- ml_engineer_job_description
- store_operations_notice
- other

IMPORTANT:

- If the question is standalone, preserve it.
- If the history identifies the reference, resolve it.
- If the history does not identify the reference,
  ask for clarification.
- Do not answer the question.
- Return ONLY valid JSON.

EXAMPLE 1: UNRESOLVED

Question: Who manages it?
History: No previous conversation.

{{
    "resolved_question": "Who manages it?",
    "route": "sql",
    "document_family": "other",
    "clarification_required": true
}}

EXAMPLE 2: RESOLVED

Question: Who manages it?

History:
USER: Which store had the highest revenue in 2025?
ASSISTANT: VoltKart Connaught Place.

{{
    "resolved_question": "Who manages VoltKart Connaught Place?",
    "route": "sql",
    "document_family": "other",
    "clarification_required": false
}}

EXAMPLE 3: DOCUMENT QUESTION

Question: What is the Gold membership return window?

{{
    "resolved_question": "What is the Gold membership return window?",
    "route": "document",
    "document_family": "return_policy",
    "clarification_required": false
}}

Now classify the actual question.
"""

    response = get_llm().invoke(prompt)

    content = get_response_text(response)

    match = re.search(
        r"\{.*\}",
        content,
        re.DOTALL
    )

    if not match:
        raise ValueError(
            "Router returned invalid JSON"
        )

    result = json.loads(match.group())

    route = result.get(
        "route",
        "document"
    )

    if route not in {
        "sql",
        "document",
        "hybrid"
    }:
        route = "document"

    resolved_question = result.get(
        "resolved_question",
        question
    )

    if (
        not isinstance(resolved_question, str)
        or not resolved_question.strip()
    ):
        resolved_question = question

    family = result.get(
        "document_family",
        "other"
    )

    valid_families = {
        "return_policy",
        "warranty_terms",
        "ml_engineer_job_description",
        "store_operations_notice",
        "other"
    }

    if family not in valid_families:
        family = "other"

    clarification_required = result.get(
        "clarification_required",
        False
    )

    return {
        "resolved_question": resolved_question.strip(),
        "route": route,
        "document_family": family,
        "clarification_required": bool(
            clarification_required
        )
    }


# --------------------------------------------------
# NODE 2: DOCUMENT RETRIEVAL
# --------------------------------------------------

def document_node(state: ChatState):

    family = state.get(
        "document_family",
        "other"
    )

    question = state.get(
        "resolved_question",
        state["question"]
    )

    # Version-aware search for known document families
    if family != "other":

        documents = search_version_aware_documents(
            query=question,
            document_family=family,
            top_k=5,
            include_older=False
        )
        if not documents:
            historical_documents = search_version_aware_documents(
                query=question,
                document_family=family,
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
                if document["metadata"].get("document_date") not in
                (None, "", "unknown")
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

    # General search for other uploaded documents
    else:

        documents = search_documents(
            query=question,
            top_k=5
        )

    if not documents:

        return {
            "retrieved_documents": [],
            "evidence": []
        }

    evidence = []

    for index, document in enumerate(
        documents,
        start=1
    ):

        metadata = document["metadata"]

        evidence.append({
            "citation_id": index,
            "text": document["text"],
            "source": metadata.get(
                "source",
                "Unknown source"
            ),
            "document_date": metadata.get(
                "document_date",
                "unknown"
            ),
            "page": metadata.get("page"),
            "section": metadata.get("section"),
            "version_status": metadata.get("version_status", "undated")
        })

    return {
        "retrieved_documents": documents,
        "evidence": evidence
    }


# --------------------------------------------------
# NODE 3: SQL QUERY GENERATION AND EXECUTION
# --------------------------------------------------

def sql_node(state: ChatState):

    schema = get_database_schema()
    if not schema:
        raise ValueError("No queryable data tables are available.")

    question = state.get(
        "resolved_question",
        state["question"]
    )

    document_evidence = state.get(
        "evidence",
        []
    )

    prompt = f"""
You are a SQLite query generator for VoltKart.

Generate ONE SQLite SELECT query for the question.

DATABASE SCHEMA:
{format_database_schema(schema)}

POSSIBLE SHARED-ID JOIN KEYS:
{json.dumps(get_database_relationships(schema))}

BUSINESS RULES (apply only when the referenced columns exist):

- Revenue = quantity * unit_price_inr *
  (1 - discount_pct / 100.0)

- Revenue includes only Delivered orders.
- Use unit_price_inr, not list_price_inr.
- Cancelled orders must not contribute to revenue.
- Currency is INR.
- For uploaded tables, use their actual column meanings; do not assume
  the bundled sales formula applies.
- Join tables only using keys present in the schema. Similar column names
  can suggest a relationship but do not assume one without evidence.
- Every JOIN must have an explicit ON condition using a listed shared-ID
  relationship. If no valid relationship exists, do not guess a join.
- Query only tables and columns listed in the live schema.
- Calculate aggregates in SQL. Never estimate or calculate result values
  mentally.

DOCUMENT EVIDENCE:
{json.dumps(document_evidence, default=str)}

HYBRID QUESTION RULES:

- Read document evidence before generating SQL.
- Extract relevant identifiers such as store_id,
  product_id, customer_id and order_id.
- Use those identifiers in SQL WHERE conditions.
- If a document identifies a store as S03,
  use WHERE store_id = 'S03' or equivalent.
- Never use opened_date to identify a store
  mentioned in a document.
- For yearly revenue, filter orders by order_date.
- Apply the Delivered status filter.

IMPORTANT:

The question may have been resolved using previous
conversation messages.

Use the standalone question below.

Return ONLY SQL.
No Markdown.
No explanation.

QUESTION:
{question}
"""

    response = get_llm().invoke(prompt)

    query = get_response_text(response)

    # Remove Markdown SQL fences if generated
    query = re.sub(
        r"^```(?:sql)?\s*",
        "",
        query,
        flags=re.I
    )

    query = re.sub(
        r"\s*```$",
        "",
        query
    )

    # Execute SQL
    results = execute_sql_query(query)

    sql_tables = sorted({
        table
        for table in schema
        if re.search(
            rf"(?<![\w]){re.escape(table)}(?![\w])",
            query,
            re.I
        )
    })

    return {
        "sql_query": query,
        "sql_results": results.to_dict(
            orient="records"
        ),
        "sql_tables": sql_tables
    }


# --------------------------------------------------
# NODE 4: FINAL ANSWER GENERATION
# --------------------------------------------------

def answer_node(state: ChatState):

    # Stop if clarification is required
    if state.get("clarification_required", False):

        return {
            "answer": (
                "Could you clarify what you are referring to? "
                "I don't have enough context in this conversation "
                "to identify what 'it' means. [C-1]"
            ),
            "citations": [{
                "citation_id": "C-1",
                "type": "conversation",
                "source": "Conversation context",
                "excerpt": state.get("question", "")
            }]
        }

    if state.get("chart_error"):
        return {
            "answer": f"{state['chart_error']} [CAP-1]",
            "citations": [{
                "citation_id": "CAP-1",
                "type": "capability",
                "source": "Chart generation",
                "excerpt": state["chart_error"]
            }]
        }

    evidence = state.get("evidence", [])
    sql_results = state.get("sql_results", [])

    if not evidence and state.get("sql_query"):
        citations = [{
            "citation_id": "SQL-1",
            "type": "database",
            "source": "VoltKart SQLite database",
            "tables": state.get("sql_tables", []),
            "executed_query": state["sql_query"]
        }]
        return {
            "answer": format_sql_results(sql_results),
            "citations": citations
        }

    if not evidence and not sql_results and not state.get("chart_data"):
        citations = [{
            "citation_id": "DOC-0",
            "type": "document_search",
            "source": "VoltKart document search",
            "query": state.get(
                "resolved_question",
                state.get("question", "")
            ),
            "match_count": 0
        }]

        return {
            "answer": (
                "I couldn't find relevant information in the available "
                "VoltKart data. [DOC-0]"
            ),
            "citations": citations
        }

    # Chart response: no LLM number generation needed
    chart = state.get("chart_data")

    if chart:

        return {
            "answer": (
                f"Here is the {chart['title']}. The values were calculated "
                "directly from the cited database tables using the SQL query. "
                "[SQL-1]"
            ),
            "citations": [{
                "citation_id": "SQL-1",
                "type": "database",
                "source": "VoltKart SQLite database",
                "tables": chart["tables"],
                "executed_query": chart["sql_query"],
            }],
        }

    sql_tables = state.get(
        "sql_tables",
        []
    )

    question = state.get(
        "resolved_question",
        state["question"]
    )

    citations = []

    # Document citations
    for item in evidence:

        citations.append({
            "citation_id": item["citation_id"],
            "type": "document",
            "source": item["source"],
            "document_date": item["document_date"],
            "page": item.get("page"),
            "section": item.get("section"),
            "version_status": item.get("version_status")
        })

    # SQL citation
    if state.get("sql_query"):

        citations.append({
            "citation_id": "SQL-1",
            "type": "database",
            "source": "VoltKart SQLite database",
            "tables": sql_tables,
            "executed_query": state["sql_query"]
        })

    # Final Gemini prompt
    prompt = f"""
You are the VoltKart AI assistant.

Answer using ONLY the supplied evidence.

CONVERSATION HISTORY:
{get_history_text(state)}

CURRENT QUESTION:
{state['question']}

RESOLVED QUESTION:
{question}

DOCUMENT EVIDENCE:
{json.dumps(evidence, default=str)}

SQL RESULTS:
{json.dumps(sql_results, default=str)}

SQL TABLES:
{json.dumps(sql_tables)}

RULES:

1. Never invent facts or numbers.
2. If evidence is insufficient, say so.
3. Make every factual sentence a separate sentence and end it with one or
   more applicable citation markers, such as [1] or [SQL-1].
4. Cite document claims using their supplied [1], [2], etc. identifiers.
5. Cite SQL-derived claims using [SQL-1]. Never recalculate SQL result values.
6. SQL evidence comes from the listed database tables.
7. Distinguish calculated values from source facts.
8. For hybrid questions, combine both evidence sources.
9. If SQL results are empty, do not invent a result.
10. Use conversation history to understand follow-up questions.
11. Answer the current question, not previous questions.
12. Do not use unrelated documents as evidence.
13. Prefer the latest document version for facts it addresses. Use an
    older or undated version only when the latest version does not contain
    the requested fact, and clearly label that citation as historical or
    undated.
14. If versions state different values for a fact that the latest version
    addresses, use the latest value and explain that older versions differ.
    If no version clearly supersedes another, explain the conflict and cite
    each conflicting source.

Return a clear, concise answer with citations.
"""

    response = get_llm().invoke(prompt)

    content = get_response_text(response)
    historical_evidence = [
        item for item in evidence
        if item.get("version_status") == "historical"
    ]
    for item in historical_evidence:
        version_date = item.get("document_date", "unknown")
        content = (
            content.rstrip()
            + "\n\n"
            + f"Historical source used: {item['source']} "
            + f"(document date: {version_date}). "
            + f"[{item['citation_id']}]"
        )

    if not validate_grounded_answer(
        content,
        citations,
        evidence,
        sql_results,
        question
    ):
        citations.append({
            "citation_id": "V-1",
            "type": "verification",
            "source": "Answer citation and numeric verification"
        })
        return {
            "answer": (
                "I couldn't provide a fully cited and numerically "
                "verifiable answer from the retrieved sources. [V-1]"
            ),
            "citations": citations
        }

    return {
        "answer": content,
        "citations": citations
    }


def format_sql_results(results, limit=100):
    if not results:
        return "The cited SQL query returned no matching rows. [SQL-1]"

    columns = list(results[0])
    if len(results) == 1 and len(columns) == 1:
        value = results[0][columns[0]]
        return f"Query result: **{columns[0]} = {value}**. [SQL-1]"

    shown_rows = results[:limit]
    headers = columns + ["Source"]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]

    for row in shown_rows:
        values = [
            str(row.get(column, ""))
            .replace("|", "\\|")
            .replace("\r\n", "<br>")
            .replace("\n", "<br>")
            for column in columns
        ]
        lines.append("| " + " | ".join(values + ["[SQL-1]"]) + " |")

    if len(results) > limit:
        lines.insert(
            0,
            f"Showing the first {limit} of {len(results)} rows. [SQL-1]"
        )

    return "\n".join(lines)


def _numeric_values(value):
    text = re.sub(r"\[(?:SQL-\d+|\d+|V-\d+|CAP-\d+|C-\d+|DOC-\d+)\]", "", str(value))
    text = re.sub(r"(?m)^\s*[-*]?\s*\d+\.\s+", "", text)
    values = set()

    for match in re.finditer(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?%?(?![\w.])", text):
        numeric = match.group().replace(",", "").rstrip("%")
        try:
            values.add(Decimal(numeric).normalize())
        except InvalidOperation:
            continue

    return values


def validate_grounded_answer(answer, citations, evidence, sql_results, question):
    citation_ids = {
        str(citation.get("citation_id"))
        for citation in citations
        if isinstance(citation, dict) and citation.get("citation_id") is not None
    }
    known_markers = {
        marker
        for marker in citation_ids
    }
    markers = set(re.findall(r"\[([A-Za-z0-9_-]+)\]", answer))
    if not markers or not markers.issubset(known_markers):
        return False

    for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer):
        sentence = sentence.strip()
        if not sentence or sentence.startswith("#"):
            continue
        if re.fullmatch(r"\|?[\s|:-]+\|?", sentence):
            continue
        sentence_markers = re.findall(r"\[([A-Za-z0-9_-]+)\]", sentence)
        if not sentence_markers or not set(sentence_markers).issubset(known_markers):
            return False

    source_text = json.dumps(
        {
            "question": question,
            "evidence": evidence,
            "sql_results": sql_results,
        },
        default=str
    )
    answer_numbers = _numeric_values(answer)
    source_numbers = _numeric_values(source_text)
    return answer_numbers.issubset(source_numbers)


# --------------------------------------------------
# NODE 5: GATHER EVIDENCE
# --------------------------------------------------

def gather_node(state: ChatState):

    # Stop all retrieval when clarification is required
    if state.get("clarification_required", False):

        return {
            "evidence": [],
            "retrieved_documents": [],
            "sql_results": [],
            "sql_query": "",
            "sql_tables": []
        }

    # Direct chart route
    if state.get("route") == "chart":
        return chart_node(state)

    updates = {}

    route = state.get(
        "route",
        "document"
    )

    # Retrieve documents first
    if route in ("document", "hybrid"):

        doc_updates = document_node(state)

        updates.update(doc_updates)

    # Execute SQL after document retrieval
    if route in ("sql", "hybrid"):

        sql_state = {
            **state,
            **updates
        }

        sql_updates = sql_node(sql_state)

        updates.update(sql_updates)

    return updates


# --------------------------------------------------
# BUILD LANGGRAPH WORKFLOW
# --------------------------------------------------

def build_graph():

    graph = StateGraph(ChatState)

    graph.add_node(
        "router",
        router_node
    )

    graph.add_node(
        "gather",
        gather_node
    )

    graph.add_node(
        "answer",
        answer_node
    )

    graph.set_entry_point("router")

    graph.add_edge(
        "router",
        "gather"
    )

    graph.add_edge(
        "gather",
        "answer"
    )

    graph.add_edge(
        "answer",
        END
    )

    return graph.compile()


# --------------------------------------------------
# COMPILE APPLICATION GRAPH
# --------------------------------------------------

app_graph = build_graph()
