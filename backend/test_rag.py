
from app.services.vector_store import (
    index_documents,
    search_documents
)

print("\n========== INDEXING DOCUMENTS ==========")

result = index_documents()
print(result)

print("\n========== TEST 1: RETURN POLICY ==========")

results = search_documents(
    "What is the return window for Gold members?",
    top_k=5
)

for item in results:
    print("\nSource:", item["metadata"]["source"])
    print("Date:", item["metadata"]["document_date"])
    print("Family:", item["metadata"]["document_family"])
    print("Distance:", round(item["distance"], 4))
    print("Text:", item["text"][:500])

print("\n========== TEST 2: WARRANTY ==========")

results = search_documents(
    "What is the extended warranty cost for two years?",
    top_k=3
)

for item in results:
    print("\nSource:", item["metadata"]["source"])
    print("Date:", item["metadata"]["document_date"])
    print("Text:", item["text"][:500])

print("\n========== TEST 3: JOB DESCRIPTION ==========")

results = search_documents(
    "What is the salary and work location for the ML Engineer role?",
    top_k=3
)

for item in results:
    print("\nSource:", item["metadata"]["source"])
    print("Date:", item["metadata"]["document_date"])
    print("Text:", item["text"][:500])
