
from collections import defaultdict

from app.ingestion.document_processor import process_documents


documents = process_documents()

print("\n========== DOCUMENT INGESTION SUMMARY ==========")

print("Total chunks:", len(documents))

families = defaultdict(set)

for item in documents:
    metadata = item["metadata"]

    families[metadata["document_family"]].add(
        metadata["source"]
    )

for family, sources in families.items():
    print(f"\n{family}")

    for source in sorted(sources):
        print("  -", source)

print("\n========== SAMPLE EXTRACTED CHUNK ==========")

if documents:
    print(documents[0]["metadata"])
    print(documents[0]["text"][:1000])
