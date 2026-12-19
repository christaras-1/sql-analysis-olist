# Validates that the tables can be joined safely. Run after clean_data.py (needs reviews_clean).
#   1. Orphan check:   does every child value exist in its parent table?
#   2. Coverage check: how many parent rows have no child rows?
#   3. Order status:   which statuses count as real sales?
from config import get_connection
from helpers import show

con = get_connection()

# ---------------------------------------------------------------
# 1. Child -> parent: every ID in a child table should exist in its parent table
# ---------------------------------------------------------------
# (child table, child column, parent table, parent column)
LINKS = [
    ("order_items",    "order_id",    "orders",    "order_id"),
    ("order_items",    "product_id",  "products",  "product_id"),
    ("order_items",    "seller_id",   "sellers",   "seller_id"),
    ("orders",         "customer_id", "customers", "customer_id"),
    ("order_payments", "order_id",    "orders",    "order_id"),
    ("reviews_clean",  "order_id",    "orders",    "order_id"),
]

orphan_queries = [
    f"""
    SELECT relationship,
           child_values,
           orphan_values,
           orphan_rows,
           CASE WHEN orphan_rows > 0 THEN 'ORPHANS' ELSE 'MATCHED' END AS status
    FROM (
        SELECT '{ct}.{cc} -> {pt}.{pc}' AS relationship,
               COUNT(DISTINCT c.{cc})    AS child_values,
               COUNT(DISTINCT CASE WHEN p.{pc} IS NULL THEN c.{cc} END) AS orphan_values,
               SUM(CASE WHEN p.{pc} IS NULL THEN 1 ELSE 0 END)          AS orphan_rows
        FROM {ct} AS c
        LEFT JOIN (SELECT DISTINCT {pc} FROM {pt}) AS p
               ON c.{cc} = p.{pc}
    )
    """
    for ct, cc, pt, pc in LINKS
]

print("\n=== Orphan check (child -> parent) ===")
show(con, " UNION ALL ".join(orphan_queries))

# ---------------------------------------------------------------
# 2. Parent -> child: how many orders are missing items, payments or a review?
# ---------------------------------------------------------------
print("\n=== Order coverage ===")
show(con, """
    SELECT COUNT(*) AS total_orders,
           SUM(CASE WHEN i.order_id IS NULL THEN 1 ELSE 0 END) AS no_items,
           SUM(CASE WHEN p.order_id IS NULL THEN 1 ELSE 0 END) AS no_payment,
           SUM(CASE WHEN r.order_id IS NULL THEN 1 ELSE 0 END) AS no_review
    FROM orders AS o
    LEFT JOIN (SELECT DISTINCT order_id FROM order_items)    AS i ON o.order_id = i.order_id
    LEFT JOIN (SELECT DISTINCT order_id FROM order_payments) AS p ON o.order_id = p.order_id
    LEFT JOIN reviews_clean                                  AS r ON o.order_id = r.order_id
""")

print("\n=== Status of orders with no items ===")
show(con, """
    SELECT o.order_status,
           COUNT(*) AS orders
    FROM orders AS o
    LEFT JOIN (SELECT DISTINCT order_id FROM order_items) AS i
           ON o.order_id = i.order_id
    WHERE i.order_id IS NULL
    GROUP BY o.order_status
    ORDER BY orders DESC
""")

# ---------------------------------------------------------------
# 3. Order status breakdown, used to decide which orders count as revenue
# ---------------------------------------------------------------
# Finding: delivered orders are 97.28% of item revenue, so analysis revenue uses delivered orders only
print("\n=== Order status breakdown ===")
show(con, """
    WITH by_status AS (
        SELECT o.order_status,
               COUNT(DISTINCT o.order_id) AS orders,
               COUNT(DISTINCT i.order_id) AS orders_with_items,
               COUNT(i.order_id)          AS item_rows,
               SUM(i.price)               AS item_revenue
        FROM orders AS o
        LEFT JOIN order_items AS i
               ON o.order_id = i.order_id
        GROUP BY o.order_status
    ),
    with_total AS (
        SELECT order_status, orders, orders_with_items, item_rows, item_revenue,
               0 AS sort_key
        FROM by_status
        UNION ALL
        SELECT 'TOTAL', SUM(orders), SUM(orders_with_items), SUM(item_rows), SUM(item_revenue),
               1
        FROM by_status
    )
    SELECT order_status,
           orders,
           orders_with_items,
           item_rows,
           ROUND(item_revenue, 2) AS item_revenue,
           ROUND(100.0 * item_revenue
                 / (SELECT item_revenue FROM with_total WHERE sort_key = 1), 2) AS pct_of_revenue
    FROM with_total
    ORDER BY sort_key, item_revenue DESC NULLS LAST
""")

con.close()