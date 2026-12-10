const revenueSql = `SELECT s.store_name, s.store_manager,
       ROUND(SUM(oi.quantity * oi.unit_price_inr *
         (1 - COALESCE(oi.discount_pct, 0) / 100.0)), 2) AS revenue_inr
FROM orders AS o
JOIN order_items AS oi ON oi.order_id = o.order_id
JOIN stores AS s ON s.store_id = o.store_id
WHERE o.order_date >= '2025-01-01' AND o.order_date < '2026-01-01'
  AND o.order_status = 'Delivered'
GROUP BY s.store_id, s.store_name, s.store_manager
ORDER BY revenue_inr DESC
LIMIT 1;`;

const returnsSql = `SELECT p.product_name, COUNT(*) AS return_count
FROM returns AS r
JOIN order_items AS oi ON oi.order_item_id = r.order_item_id
JOIN products AS p ON p.product_id = oi.product_id
GROUP BY p.product_id, p.product_name
ORDER BY return_count DESC
LIMIT 5;`;

const trendsSql = `SELECT strftime('%Y-%m', o.order_date) AS month,
       o.channel, COUNT(DISTINCT o.order_id) AS delivered_orders
FROM orders AS o
WHERE o.order_date >= '2025-01-01' AND o.order_date < '2026-01-01'
  AND o.order_status = 'Delivered'
GROUP BY month, o.channel
ORDER BY month, o.channel;`;

function response(answer, sql, tables) {
  return {
    answer,
    sql_query: sql,
    citations: sql ? [{
      citation_id: "SQL-1",
      type: "database",
      source: "VoltKart sample SQLite dataset (local demo)",
      tables,
      executed_query: sql,
    }] : [],
    timestamp: new Date().toISOString(),
  };
}

export function getDemoResponse(question, history = []) {
  const normalized = question.toLowerCase();
  const previousContext = history
    .filter((message) => message.role === "assistant")
    .map((message) => message.content || "")
    .join(" ")
    .toLowerCase();
  if (normalized.includes("customer") && (normalized.includes("spend") || normalized.includes("top")) && normalized.includes("2025") && (normalized.includes("store") || normalized.includes("there") || previousContext.includes("connaught place"))) {
    const customerSql = `SELECT c.customer_id, c.full_name,
       ROUND(SUM(oi.quantity * oi.unit_price_inr *
         (1 - COALESCE(oi.discount_pct, 0) / 100.0)), 2) AS spend_inr
FROM orders AS o
JOIN order_items AS oi ON oi.order_id = o.order_id
JOIN customers AS c ON c.customer_id = o.customer_id
JOIN stores AS s ON s.store_id = o.store_id
WHERE o.order_date >= '2025-01-01' AND o.order_date < '2026-01-01'
  AND o.order_status = 'Delivered'
  AND s.store_name = 'VoltKart Connaught Place'
GROUP BY c.customer_id, c.full_name
ORDER BY spend_inr DESC
LIMIT 3;`;
    return response(
      "For **VoltKart Connaught Place** in 2025, the top customers by delivered order-item spend after discounts were:\n\n| Customer | Spend (INR) |\n|---|---:|\n| Aarav Kulkarni | ₹8,15,723.40 |\n| Ishaan Sharma | ₹6,09,659.80 |\n| Varun Mishra | ₹4,37,761.95 |\n\n[SQL-1]",
      customerSql,
      ["orders", "order_items", "customers", "stores"],
    );
  }
  if (normalized.includes("2025") && (normalized.includes("revenue") || normalized.includes("sales")) && (normalized.includes("store") || normalized.includes("manage"))) {
    return response(
      "**VoltKart Connaught Place** had the highest 2025 revenue at **₹58,39,148.75**. It is managed by **Vikram Sethi**. Revenue is calculated from delivered order items after discounts. [SQL-1]",
      revenueSql,
      ["orders", "order_items", "stores"],
    );
  }
  if (normalized.includes("return") && (normalized.includes("product") || normalized.includes("most"))) {
    return response(
      "**Nexora X12 Pro** had the most returns (**9**), followed by **Auralis Pods Max ANC** (**8**) and **Zephyr FitBand 5** (**6**). [SQL-1]",
      returnsSql,
      ["returns", "order_items", "products"],
    );
  }
  if (normalized.includes("monthly") || (normalized.includes("trend") && normalized.includes("channel"))) {
    return response(
      "For delivered 2025 orders, in-store orders peaked in **February (34)** and online orders peaked in **May (33)**. The SQL below shows the monthly count for both channels. [SQL-1]",
      trendsSql,
      ["orders"],
    );
  }
  return response(
    "You’re in **local demo mode**. I can answer the sample sales, returns, and monthly trend questions from the bundled VoltKart data. For live questions over uploaded data or documents, start the FastAPI backend and configure `GOOGLE_API_KEY`.",
    "",
    [],
  );
}

export async function previewLocalFile(file, extension) {
  if (extension === "csv") {
    const text = await file.text();
    const lines = text.split(/\r?\n/).filter((line) => line.trim().length > 0);
    const columns = (lines[0] || "").split(",").length;
    return `CSV preview: ${Math.max(0, lines.length - 1)} data rows · ${columns} columns. Kept in this browser session only; not added to the query database.`;
  }
  if (extension === "txt") {
    const text = await file.text();
    return `Text file opened locally (${text.length.toLocaleString()} characters). Preview only; document indexing requires the backend.`;
  }
  return `Added to this browser session. Preview only; document extraction and indexing require the backend.`;
}
