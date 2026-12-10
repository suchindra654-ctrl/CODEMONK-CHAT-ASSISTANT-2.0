
from app.graph.workflow import app_graph


questions = [
    "Which store had the highest revenue in 2025?",
    "What is the return window for Gold members?",
    "What is the two-year VoltCare warranty price?",
    "Where is the ML Engineer role located and what is its salary?"
]

for question in questions:

    print("\n" + "=" * 65)
    print("QUESTION:", question)

    result = app_graph.invoke({
        "question": question
    })

    print("\nANSWER:")
    print(result.get("answer"))

    print("\nROUTE:")
    print(result.get("route"))

    print("\nSQL QUERY:")
    print(result.get("sql_query"))

    print("\nCITATIONS:")
    print(result.get("citations"))
