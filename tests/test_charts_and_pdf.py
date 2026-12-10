import json

import pandas as pd
import pymupdf
import pytest
from sqlalchemy import create_engine, text

from app.graph import workflow
from app.services import chart_service, sql_service
from app.services.pdf_service import create_conversation_pdf


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Draw a bar chart for revenue by product category", "bar"),
        ("Show revenue by category as a pie chart", "pie"),
        ("Graph smartphone units sold each month", "line"),
        ("Draw a chart of patient diagnoses", "auto"),
        ("Draw a bar chart of patient diagnoses", "bar"),
        ("Draw a scatter chart of diagnoses", "unsupported")
    ]
)
def test_chart_intent_support_and_rejection(question, expected):
    assert workflow.detect_chart_type(question) == expected


def test_unsupported_chart_request_returns_explanation_without_llm():
    updates = workflow.chart_node({
        "chart_type": "unsupported"
    })
    result = workflow.answer_node(updates)

    assert "supported chart types are bar, line, and pie" in result["answer"].lower()
    assert result["citations"][0]["citation_id"] == "CAP-1"


def test_empty_evidence_does_not_generate_unsupported_facts(monkeypatch):
    def unexpected_llm_call():
        raise AssertionError("LLM should not be called without evidence")

    monkeypatch.setattr(workflow, "get_llm", unexpected_llm_call)
    result = workflow.answer_node({
        "question": "What is the return period for a product not in policy?",
        "route": "document",
        "evidence": [],
        "sql_results": []
    })

    assert "couldn't find relevant information" in result["answer"]
    assert result["citations"][0]["type"] == "document_search"


def test_sql_only_answer_renders_exact_database_result_without_recalculating():
    result = workflow.answer_node({
        "question": "How many rows?",
        "route": "sql",
        "evidence": [],
        "sql_results": [{"row_count": 123}],
        "sql_tables": ["uploaded_sales"],
        "sql_query": "SELECT COUNT(*) AS row_count FROM uploaded_sales"
    })

    assert "row_count = 123" in result["answer"]
    assert "[SQL-1]" in result["answer"]
    assert result["citations"][0]["executed_query"].startswith("SELECT")


@pytest.mark.parametrize(
    "answer",
    [
        "There are 4 policies.",
        "There are 99 policies. [1]",
    ]
)
def test_answer_fails_closed_for_missing_citation_or_unsupported_number(
    monkeypatch,
    answer
):
    class FakeLLM:
        def invoke(self, prompt):
            class Response:
                content = answer

            return Response()

    monkeypatch.setattr(workflow, "get_llm", lambda: FakeLLM())
    result = workflow.answer_node({
        "question": "How many policies?",
        "resolved_question": "How many policies?",
        "evidence": [{
            "citation_id": 1,
            "text": "There are 4 policies.",
            "source": "policies.txt",
            "document_date": "2025-01-01",
            "page": 1,
        }],
        "sql_results": [],
        "sql_query": "",
    })

    assert "couldn't provide a fully cited" in result["answer"]
    assert result["answer"].endswith("[V-1]")
    assert result["citations"][-1]["citation_id"] == "V-1"


def test_clarification_response_has_conversation_provenance():
    result = workflow.answer_node({
        "question": "Who manages it?",
        "clarification_required": True
    })

    assert result["citations"][0]["source"] == "Conversation context"


def test_sql_generation_uses_live_uploaded_schema(monkeypatch):
    class FakeLLM:
        def invoke(self, prompt):
            assert "uploaded_sales (region TEXT, revenue REAL)" in prompt
            assert "customers(customer_id" not in prompt

            class Response:
                content = "SELECT region, SUM(revenue) FROM uploaded_sales GROUP BY region"

            return Response()

    monkeypatch.setattr(workflow, "get_database_schema", lambda: {
        "uploaded_sales": [
            {"name": "region", "type": "TEXT"},
            {"name": "revenue", "type": "REAL"},
        ]
    })
    monkeypatch.setattr(workflow, "get_llm", lambda: FakeLLM())
    monkeypatch.setattr(
        workflow,
        "execute_sql_query",
        lambda query: pd.DataFrame([{"region": "North", "SUM(revenue)": 12}])
    )

    result = workflow.sql_node({
        "question": "Revenue by region",
        "resolved_question": "Revenue by region"
    })

    assert result["sql_tables"] == ["uploaded_sales"]
    assert result["sql_results"] == [{"region": "North", "SUM(revenue)": 12}]


def test_custom_chart_uses_uploaded_table_and_returns_executed_sql(monkeypatch):
    generated = {
        "sql_query": (
            "SELECT region, SUM(revenue) AS total_revenue "
            "FROM uploaded_sales GROUP BY region"
        ),
        "chart_type": "bar",
        "title": "Revenue by region",
        "x_key": "region",
        "y_key": "total_revenue",
        "unit": "USD",
    }

    class FakeLLM:
        def invoke(self, prompt):
            assert "uploaded_sales (region TEXT, revenue REAL)" in prompt

            class Response:
                content = json.dumps(generated)

            return Response()

    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE uploaded_sales (region TEXT, revenue REAL)"
        ))
        connection.execute(text(
            "INSERT INTO uploaded_sales VALUES ('North', 123.5)"
        ))
        connection.execute(text(
            "INSERT INTO uploaded_sales VALUES ('North', 10.0)"
        ))
        connection.execute(text(
            "INSERT INTO uploaded_sales VALUES ('South', 4.5)"
        ))

    monkeypatch.setattr(sql_service, "engine", engine)
    monkeypatch.setattr(chart_service, "get_llm", lambda: FakeLLM())

    chart = chart_service.get_chart_data(
        "bar",
        "Make a bar chart of revenue by region."
    )

    assert chart["data"] == [
        {"region": "North", "total_revenue": 133.5},
        {"region": "South", "total_revenue": 4.5},
    ]
    assert chart["tables"] == ["uploaded_sales"]
    assert "GROUP BY region" in chart["sql_query"]
    assert "LIMIT 100" in chart["sql_query"]
    engine.dispose()


def test_non_2025_bundled_chart_uses_requested_year(monkeypatch):
    class FakeLLM:
        def invoke(self, prompt):
            assert "2024" in prompt

            class Response:
                content = json.dumps({
                    "sql_query": "SELECT category, SUM(revenue) AS total FROM orders GROUP BY category",
                    "chart_type": "bar",
                    "title": "2024 revenue",
                    "x_key": "category",
                    "y_key": "total",
                    "unit": "INR",
                })

            return Response()

    schema = {
        "orders": [{"name": "order_date", "type": "TEXT"}],
        "order_items": [{"name": "quantity", "type": "INTEGER"}],
        "products": [{"name": "category", "type": "TEXT"}],
    }
    monkeypatch.setattr(chart_service, "get_database_schema", lambda: schema)
    monkeypatch.setattr(chart_service, "get_llm", lambda: FakeLLM())
    monkeypatch.setattr(
        chart_service,
        "execute_sql_query",
        lambda query: pd.DataFrame([{"category": "Phones", "total": 10}])
    )

    chart = chart_service.get_chart_data(
        "bar",
        "Draw a bar chart for revenue by product category in 2024."
    )

    assert chart["title"] == "2024 revenue"
    assert "generated_chart" in chart["sql_query"]


def test_document_node_requests_older_versions_and_preserves_location(monkeypatch):
    calls = []

    def fake_search(query, document_family, top_k, include_older):
        calls.append(include_older)
        if not include_older:
            return []
        return [{
            "text": "Historical policy clause.",
            "metadata": {
                "source": "return-policy-2023.pdf",
                "document_date": "2023-01-01",
                "page": 4,
                "section": "Refund eligibility",
                "version_status": "historical",
            },
        }]

    monkeypatch.setattr(
        workflow,
        "search_version_aware_documents",
        fake_search
    )
    result = workflow.document_node({
        "question": "What did the old policy say?",
        "resolved_question": "What did the old policy say?",
        "document_family": "return_policy",
    })

    assert result["evidence"][0]["page"] == 4
    assert result["evidence"][0]["section"] == "Refund eligibility"
    assert result["evidence"][0]["version_status"] == "historical"
    assert calls == [False, True]


def test_document_node_uses_latest_version_when_it_has_a_match(monkeypatch):
    def fake_search(query, document_family, top_k, include_older):
        if include_older:
            raise AssertionError("Older versions must not override a latest match")
        return [{
            "text": "Current policy value.",
            "metadata": {
                "source": "return-policy-2025.pdf",
                "document_date": "2025-01-01",
                "version_status": "latest",
            },
        }]

    monkeypatch.setattr(
        workflow,
        "search_version_aware_documents",
        fake_search
    )
    result = workflow.document_node({
        "question": "What is the current return period?",
        "resolved_question": "What is the current return period?",
        "document_family": "return_policy",
    })

    assert result["evidence"][0]["version_status"] == "latest"


def test_hybrid_answer_returns_exact_document_and_sql_citations(monkeypatch):
    class FakeLLM:
        def invoke(self, prompt):
            assert "[1]" in prompt
            assert "[2]" in prompt
            assert "SQL-1" in prompt
            assert "versions state different values" in prompt.lower()

            class Response:
                content = "The answer uses both sources [1] [SQL-1]."

            return Response()

    monkeypatch.setattr(workflow, "get_llm", lambda: FakeLLM())
    result = workflow.answer_node({
        "question": "Combine policy and sales facts",
        "route": "hybrid",
        "evidence": [
            {
                "citation_id": 1,
                "text": "Policy allows 30 days.",
                "source": "policy-a.txt",
                "document_date": "2025-09-01"
            },
            {
                "citation_id": 2,
                "text": "Policy allows 14 days.",
                "source": "policy-b.txt",
                "document_date": "2025-09-01"
            }
        ],
        "sql_results": [{"revenue_inr": 100}],
        "sql_tables": ["orders"],
        "sql_query": "SELECT revenue_inr FROM orders"
    })

    assert [citation["citation_id"] for citation in result["citations"]] == [
        1, 2, "SQL-1"
    ]
    assert [citation["type"] for citation in result["citations"]] == [
        "document", "document", "database"
    ]


def test_unsupported_chart_type_is_explicit():
    with pytest.raises(ValueError, match="Unsupported chart type"):
        chart_service.get_chart_data("scatter")


def test_export_paginates_long_chat_and_includes_chart():
    messages = []
    for index in range(18):
        messages.extend([
            {
                "role": "user",
                "content": f"Question {index}: " + ("question details " * 25),
                "timestamp": "2025-01-01T00:00:00+00:00"
            },
            {
                "role": "assistant",
                "content": f"Answer {index}: " + ("grounded answer " * 30),
                "timestamp": "2025-01-01T00:00:01+00:00",
                "citations": [{
                    "citation_id": "SQL-1",
                    "source": "VoltKart SQLite database",
                    "tables": ["uploaded_sales"],
                    "page": 2,
                    "section": "Sales",
                    "executed_query": "SELECT region, SUM(revenue) FROM uploaded_sales GROUP BY region"
                }],
                "sql_query": "SELECT region, SUM(revenue) FROM uploaded_sales GROUP BY region",
                "chart_data": {
                    "chart_type": "bar",
                    "title": "Revenue by category",
                    "x_key": "category",
                    "y_key": "revenue_inr",
                    "data": [
                        {"category": "Phones", "revenue_inr": 120},
                        {"category": "Accessories", "revenue_inr": 45}
                    ],
                    "unit": "INR"
                } if index == 0 else None
            }
        ])

    output = create_conversation_pdf(
        {"title": "Long demo chat"},
        messages
    )
    document = pymupdf.open(stream=output.getvalue(), filetype="pdf")
    extracted_text = "\n".join(page.get_text() for page in document)

    assert document.page_count > 1
    assert "Revenue by category" in extracted_text
    assert "VoltKart SQLite database" in extracted_text
    assert "uploaded_sales" in extracted_text
    assert "Page: 2" in extracted_text
    assert "Section: Sales" in extracted_text


def test_export_renders_empty_chart_data_without_failing():
    output = create_conversation_pdf(
        {"title": "Empty chart"},
        [{
            "role": "assistant",
            "content": "No values were available.",
            "chart_data": {
                "chart_type": "bar",
                "data": []
            }
        }]
    )
    document = pymupdf.open(stream=output.getvalue(), filetype="pdf")

    assert "No chart data available" in document[0].get_text()
