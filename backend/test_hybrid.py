
from app.graph.workflow import app_graph

questions = [
    "What is the refund amount for customers in the South region, and what is the latest refund processing timeline?",
    "Which store was closed in December 2025, and what was its revenue from delivered orders during that year?"
]

for question in questions:
    print("\n" + "=" * 70)
    print("QUESTION:", question)

    result = app_graph.invoke({
        "question": question
    })

    print("\nROUTE:", result.get("route"))
    print("\nANSWER:", result.get("answer"))

    print("\nSQL QUERY:")
    print(result.get("sql_query"))

    print("\nDOCUMENT EVIDENCE:")
    for item in result.get("evidence", []):
        print(item["source"], item["document_date"])

    print("\nCITATIONS:")
    print(result.get("citations"))
