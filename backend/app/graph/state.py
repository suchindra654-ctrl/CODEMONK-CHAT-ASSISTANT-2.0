
import operator
from typing import TypedDict, Optional, List, Dict, Any, Annotated


class ChatState(TypedDict, total=False):

    # Current question and conversation memory
    question: str
    resolved_question: str
    chat_id: str
    chat_history: List[Dict[str, str]]

    # Routing
    route: str
    document_family: str
    clarification_required: bool

    # SQL information
    sql_query: str
    sql_results: Any
    sql_tables: List[str]
    chart_type: str
    chart_data: Dict[str, Any]
    chart_error: str

    # Document retrieval
    retrieved_documents: List[Dict[str, Any]]

    # Combined evidence
    evidence: Annotated[
        List[Dict[str, Any]],
        operator.add
    ]

    # Final response
    answer: str
    citations: List[Dict[str, Any]]

    # Error handling
    error: Optional[str]
