
from app.services.vector_store import (
    search_version_aware_documents
)


def test_search(question, family):
    print("\nQUESTION:", question)

    results = search_version_aware_documents(
        query=question,
        document_family=family,
        top_k=5
    )

    for result in results:
        print("\nSource:", result["metadata"]["source"])
        print("Date:", result["metadata"]["document_date"])
        print("Distance:", round(result["distance"], 4))
        print("Text:", result["text"][:700])


test_search(
    "What is the return window for Gold members?",
    "return_policy"
)

test_search(
    "What is the price of two year extended warranty?",
    "warranty_terms"
)

test_search(
    "What are the salary and work location details?",
    "ml_engineer_job_description"
)

print("\n========== HISTORICAL SEARCH TEST ==========")

old_results = search_version_aware_documents(
    query="What was the Gold member return window?",
    document_family="return_policy",
    include_older=True
)

for result in old_results:
    print(
        result["metadata"]["document_date"],
        result["metadata"]["source"]
    )
