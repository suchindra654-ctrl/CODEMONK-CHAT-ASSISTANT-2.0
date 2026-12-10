
from app.services.sql_service import execute_sql_query


def get_top_store_2025():
    """Find the store with the highest delivered revenue in 2025."""

    query = """
        SELECT
            s.store_id,
            s.store_name,
            s.store_manager,
            ROUND(
                SUM(
                    oi.quantity * oi.unit_price_inr *
                    (1 - oi.discount_pct / 100.0)
                ), 2
            ) AS revenue_inr
        FROM stores s
        JOIN orders o ON s.store_id = o.store_id
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.order_status = 'Delivered'
          AND o.order_date >= '2025-01-01'
          AND o.order_date < '2026-01-01'
        GROUP BY s.store_id, s.store_name, s.store_manager
        ORDER BY revenue_inr DESC
        LIMIT 1
    """

    return execute_sql_query(query)


def get_top_customers_at_store(store_id: str):
    """Find the top three customers by delivered spend at a store in 2025."""

    query = """
        SELECT
            c.customer_id,
            c.full_name,
            ROUND(
                SUM(
                    oi.quantity * oi.unit_price_inr *
                    (1 - oi.discount_pct / 100.0)
                ), 2
            ) AS total_spend_inr
        FROM customers c
        JOIN orders o ON c.customer_id = o.customer_id
        JOIN order_items oi ON o.order_id = oi.order_id
        WHERE o.store_id = :store_id
          AND o.order_status = 'Delivered'
          AND o.order_date >= '2025-01-01'
          AND o.order_date < '2026-01-01'
        GROUP BY c.customer_id, c.full_name
        ORDER BY total_spend_inr DESC
        LIMIT 3
    """

    return execute_sql_query(query, {"store_id": store_id})


def get_most_returned_product():
    """Find the most frequently returned product and its common reason."""

    query = """
        WITH product_returns AS (
            SELECT
                p.product_id,
                p.product_name,
                COUNT(r.return_id) AS return_count
            FROM returns r
            JOIN order_items oi ON r.order_item_id = oi.order_item_id
            JOIN products p ON oi.product_id = p.product_id
            GROUP BY p.product_id, p.product_name
        ),
        top_product AS (
            SELECT *
            FROM product_returns
            ORDER BY return_count DESC
            LIMIT 1
        )
        SELECT
            tp.product_id,
            tp.product_name,
            tp.return_count,
            r.return_reason,
            COUNT(*) AS reason_count
        FROM top_product tp
        JOIN products p ON tp.product_id = p.product_id
        JOIN order_items oi ON p.product_id = oi.product_id
        JOIN returns r ON oi.order_item_id = r.order_item_id
        GROUP BY
            tp.product_id,
            tp.product_name,
            tp.return_count,
            r.return_reason
        ORDER BY reason_count DESC
    """

    return execute_sql_query(query)


def get_platinum_bengaluru_laptop_customers():
    """Find Platinum Bengaluru customers who bought laptops in Q1 2026."""

    query = """
        SELECT DISTINCT
            c.customer_id,
            c.full_name,
            c.home_city,
            c.loyalty_tier
        FROM customers c
        JOIN orders o ON c.customer_id = o.customer_id
        JOIN order_items oi ON o.order_id = oi.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE c.loyalty_tier = 'Platinum'
          AND c.home_city = 'Bengaluru'
          AND LOWER(p.category) LIKE '%laptop%'
          AND o.order_status = 'Delivered'
          AND o.order_date >= '2026-01-01'
          AND o.order_date < '2026-04-01'
        ORDER BY c.full_name
    """

    return execute_sql_query(query)


def get_refund_amount_by_region():
    """Calculate total refunds by the region of the order's store."""

    query = """
        SELECT
            s.region,
            ROUND(SUM(r.refund_amount_inr), 2) AS total_refund_inr
        FROM returns r
        JOIN order_items oi ON r.order_item_id = oi.order_item_id
        JOIN orders o ON oi.order_id = o.order_id
        JOIN stores s ON o.store_id = s.store_id
        GROUP BY s.region
        ORDER BY total_refund_inr DESC
    """

    return execute_sql_query(query)
