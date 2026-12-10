# Evaluation exports

These PDFs are reference conversations generated through the application's `create_conversation_pdf` exporter. They use the bundled VoltKart SQLite dataset and included dated policy examples; they are reproducible examples, not captured Gemini sessions.

- `cross-table-revenue-follow-up.pdf` — asks for 2025 revenue by store and manager, then follows up for the top three customers. The stated results are computed with SQL joins across stores, orders, order items, and customers; citations include the executed SQL. The PDF includes an inline bar chart.
  - Expected top store: VoltKart Connaught Place (S04), managed by Vikram Sethi, INR 5,839,148.75 delivered revenue.
  - Expected top three customers at S04: Aarav Kulkarni (INR 815,723.40), Ishaan Sharma (INR 609,659.80), and Varun Mishra (INR 437,761.95).
- `dated-document-version-answer.pdf` — compares refund timelines in the 2025-09-01, 2025-01-15, and 2024-04-01 policy versions. It cites the latest 5-business-day answer and identifies older 7- and 10-day values as historical, with filename, date, and section/page.

The app's export was visually inspected after rendering each PDF page. To create a fresh export from a running demo, open a chat and use **Export PDF**.
