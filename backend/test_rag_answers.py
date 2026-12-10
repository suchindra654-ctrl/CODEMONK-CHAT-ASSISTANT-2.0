
from backend.app.services.rag_service import answer_document_question


questions = [
    (
        "What is the return window for Gold members?",
        "return_policy"
    ),
    (
        "What is the refund processing time?",
        "return_policy"
    ),
    (
        "What is the two-year VoltCare warranty price?",
        "warranty_terms"
    ),
    (
        "Where is the ML Engineer role located and what is the salary?",
        "ml_engineer_job_description"
    ),
]

for question, family in questions:

    print("\n" + "=" * 65)
    print("QUESTION:", question)

    result = answer_document_question(
        question,
        family
    )

    print("\nANSWER:")
    print(result["answer"])

    print("\nCITATIONS:")

    for citation in result["citations"]:
        print(
            f"[{citation['citation_id']}] "
            f"{citation['source']} "
            f"({citation['document_date']})"
        )
