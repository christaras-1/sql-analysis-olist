# Business questions answered with joins across the Olist tables.
# Revenue rule: includes only item price for delivered orders (freight excluded).
# See validate_joins.py for reason (delivered = 97.28% of item revenue; canceled orders still carry items).

from config import OUTPUT_DIR, get_connection
from helpers import export_to_excel, show

con = get_connection()

# Rows shown in the console for each question (the full result is kept for the Excel export later)
PREVIEW_ROWS = {
    "1_revenue_by_category": 15,
    "2_top_sellers": 10,
    "3_revenue_by_customer_state": 10,
    "4_review_coverage_by_status": 10,
    "5_top_seller_per_state": 10,
    "6_delivery_time_by_state": 10,
    "7_review_score_by_category": 10,
    "8_payment_mix_top_categories": 10,
    "9_monthly_revenue": 30,
    "10_repeat_vs_one_time_customers": 10,
}

# Total item revenue from delivered orders, used to reconcile every revenue question
DELIVERED_TOTAL_SQL = """
    SELECT ROUND(SUM(i.price), 2)
    FROM order_items AS i
    JOIN orders AS o ON i.order_id = o.order_id
    WHERE o.order_status = 'delivered'
"""

QUERIES = {}

# ---------------------------------------------------------------
# Q1. Revenue by product category
# Joins: order_items -> orders (status filter) and order_items -> products_clean (English category)
# ---------------------------------------------------------------
QUERIES["1_revenue_by_category"] = """
    WITH by_category AS (
        SELECT p.category_english,
               COUNT(DISTINCT i.order_id) AS orders,
               COUNT(*)                   AS items_sold,
               SUM(i.price)               AS revenue
        FROM order_items AS i
        JOIN orders AS o
          ON i.order_id = o.order_id
        JOIN products_clean AS p
          ON i.product_id = p.product_id
        WHERE o.order_status = 'delivered'
        GROUP BY p.category_english
    )
    SELECT RANK() OVER (ORDER BY revenue DESC)                  AS rnk,
           category_english,
           orders,
           items_sold,
           ROUND(revenue, 2)                                    AS revenue,
           ROUND(revenue / items_sold, 2)                       AS avg_item_price,
           ROUND(100.0 * revenue / SUM(revenue) OVER (), 2)     AS pct_of_revenue,
           ROUND(100.0 * SUM(revenue) OVER (ORDER BY revenue DESC)
                 / SUM(revenue) OVER (), 2)                     AS cumulative_pct
    FROM by_category
    ORDER BY rnk
"""

# ---------------------------------------------------------------
# Q2. Top sellers by revenue, with their location
# Joins: order_items -> orders (status filter) and order_items -> sellers (city and state)
# ---------------------------------------------------------------
QUERIES["2_top_sellers"] = """
    WITH by_seller AS (
        SELECT s.seller_id,
               s.seller_city,
               s.seller_state,
               COUNT(DISTINCT i.order_id) AS orders,
               COUNT(*)                   AS items_sold,
               SUM(i.price)               AS revenue
        FROM order_items AS i
        JOIN orders AS o
          ON i.order_id = o.order_id
        JOIN sellers AS s
          ON i.seller_id = s.seller_id
        WHERE o.order_status = 'delivered'
        GROUP BY s.seller_id, s.seller_city, s.seller_state
    )
    SELECT RANK() OVER (ORDER BY revenue DESC)                  AS rnk,
           seller_id,
           seller_city,
           seller_state,
           orders,
           items_sold,
           ROUND(revenue, 2)                                    AS revenue,
           ROUND(100.0 * revenue / SUM(revenue) OVER (), 2)     AS pct_of_revenue,
           ROUND(100.0 * SUM(revenue) OVER (ORDER BY revenue DESC)
                 / SUM(revenue) OVER (), 2)                     AS cumulative_pct
    FROM by_seller
    ORDER BY rnk
"""

# ---------------------------------------------------------------
# Q3. Revenue and average order value by customer state
# Order value is built first (one row per order) so items never multiply order counts.
# Joins: orders -> order_items (order value), then orders -> customers (state)
# ---------------------------------------------------------------
QUERIES["3_revenue_by_customer_state"] = """
    WITH order_value AS (
        SELECT o.order_id,
               o.customer_id,
               SUM(i.price) AS order_revenue
        FROM orders AS o
        JOIN order_items AS i
          ON o.order_id = i.order_id
        WHERE o.order_status = 'delivered'
        GROUP BY o.order_id, o.customer_id
    ),
    by_state AS (
        SELECT c.customer_state,
               COUNT(*)               AS orders,
               SUM(v.order_revenue)   AS revenue
        FROM order_value AS v
        JOIN customers AS c
          ON v.customer_id = c.customer_id
        GROUP BY c.customer_state
    )
    SELECT RANK() OVER (ORDER BY revenue DESC)                  AS rnk,
           customer_state,
           orders,
           ROUND(revenue, 2)                                    AS revenue,
           ROUND(revenue / orders, 2)                           AS avg_order_value,
           ROUND(100.0 * revenue / SUM(revenue) OVER (), 2)     AS pct_of_revenue
    FROM by_state
    ORDER BY rnk
"""

# ---------------------------------------------------------------
# Q4. Review coverage by order status (all statuses, not only delivered)
# Joins: orders LEFT JOIN reviews_clean (keeps orders that have no review)
# ---------------------------------------------------------------
QUERIES["4_review_coverage_by_status"] = """
    SELECT o.order_status,
           COUNT(*)                                             AS orders,
           COUNT(r.order_id)                                    AS with_review,
           COUNT(*) - COUNT(r.order_id)                         AS without_review,
           ROUND(100.0 * (COUNT(*) - COUNT(r.order_id)) / COUNT(*), 2) AS pct_without_review
    FROM orders AS o
    LEFT JOIN reviews_clean AS r
           ON o.order_id = r.order_id
    GROUP BY o.order_status
    ORDER BY orders DESC
"""

# ---------------------------------------------------------------
# Q5. Top seller in each seller state, and their share of the state's revenue
# Window functions: ROW_NUMBER and SUM partitioned by state
# ---------------------------------------------------------------
QUERIES["5_top_seller_per_state"] = """
    WITH by_seller AS (
        SELECT s.seller_state,
               s.seller_id,
               COUNT(DISTINCT i.order_id) AS orders,
               SUM(i.price)               AS revenue
        FROM order_items AS i
        JOIN orders AS o
          ON i.order_id = o.order_id
        JOIN sellers AS s
          ON i.seller_id = s.seller_id
        WHERE o.order_status = 'delivered'
        GROUP BY s.seller_state, s.seller_id
    ),
    ranked AS (
        SELECT *,
               ROW_NUMBER() OVER (PARTITION BY seller_state ORDER BY revenue DESC) AS rank_in_state,
               COUNT(*)     OVER (PARTITION BY seller_state)                       AS sellers_in_state,
               SUM(revenue) OVER (PARTITION BY seller_state)                       AS state_revenue
        FROM by_seller
    )
    SELECT seller_state,
           sellers_in_state,
           seller_id          AS top_seller_id,
           orders,
           ROUND(revenue, 2)       AS seller_revenue,
           ROUND(state_revenue, 2) AS state_revenue,
           ROUND(100.0 * revenue / state_revenue, 2) AS pct_of_state_revenue
    FROM ranked
    WHERE rank_in_state = 1
    ORDER BY state_revenue DESC
"""

# ---------------------------------------------------------------
# Q6. Delivery time and late deliveries by customer state (delivered orders with a delivery date)
# Joins: orders -> customers
# ---------------------------------------------------------------
QUERIES["6_delivery_time_by_state"] = """
    SELECT c.customer_state,
           COUNT(*) AS delivered_orders,
           ROUND(AVG(DATE_DIFF('second', o.order_purchase_timestamp,
                                         o.order_delivered_customer_date)) / 86400.0, 1) AS avg_delivery_days,
           ROUND(100.0 * SUM(CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
                                  THEN 1 ELSE 0 END) / COUNT(*), 2) AS pct_late
    FROM orders AS o
    JOIN customers AS c
      ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
      AND o.order_delivered_customer_date IS NOT NULL
    GROUP BY c.customer_state
    ORDER BY avg_delivery_days DESC
"""

# ---------------------------------------------------------------
# Q7. Review score by product category (categories with at least 100 reviewed orders)
# Joins: items -> orders -> products_clean give distinct (order, category) pairs, then reviews_clean.
# DISTINCT pairs stop an order with several items of one category counting its review more than once.
# ---------------------------------------------------------------
QUERIES["7_review_score_by_category"] = """
    WITH order_category AS (
        SELECT DISTINCT i.order_id,
                        p.category_english
        FROM order_items AS i
        JOIN orders AS o
          ON i.order_id = o.order_id
        JOIN products_clean AS p
          ON i.product_id = p.product_id
        WHERE o.order_status = 'delivered'
    ),
    by_category AS (
        SELECT oc.category_english,
               COUNT(*)            AS reviewed_orders,
               AVG(r.review_score) AS avg_score,
               SUM(CASE WHEN r.review_score <= 2 THEN 1 ELSE 0 END) AS low_scores
        FROM order_category AS oc
        JOIN reviews_clean AS r
          ON oc.order_id = r.order_id
        GROUP BY oc.category_english
        HAVING COUNT(*) >= 100
    )
    SELECT RANK() OVER (ORDER BY avg_score DESC)           AS rnk,
           category_english,
           reviewed_orders,
           ROUND(avg_score, 2)                              AS avg_score,
           ROUND(100.0 * low_scores / reviewed_orders, 2)   AS pct_low_scores
    FROM by_category
    ORDER BY rnk
"""

# ---------------------------------------------------------------
# Q8. Payment type mix for the 10 highest-revenue categories
# Percentages are the share of a category's orders that used each payment type.
# An order can use more than one type, so each row can add up to more than 100%.
# Both sides are reduced to distinct pairs before joining so payment rows never multiply orders.
# ---------------------------------------------------------------
QUERIES["8_payment_mix_top_categories"] = """
    WITH order_category AS (
        SELECT DISTINCT i.order_id,
                        p.category_english
        FROM order_items AS i
        JOIN orders AS o
          ON i.order_id = o.order_id
        JOIN products_clean AS p
          ON i.product_id = p.product_id
        WHERE o.order_status = 'delivered'
    ),
    top_categories AS (
        SELECT p.category_english
        FROM order_items AS i
        JOIN orders AS o
          ON i.order_id = o.order_id
        JOIN products_clean AS p
          ON i.product_id = p.product_id
        WHERE o.order_status = 'delivered'
        GROUP BY p.category_english
        ORDER BY SUM(i.price) DESC
        LIMIT 10
    ),
    order_payment AS (
        SELECT order_id,
               COUNT(DISTINCT payment_type) AS types_used,
               MIN(payment_type)            AS only_type
        FROM order_payments
        GROUP BY order_id
    )
    SELECT oc.category_english,
           COUNT(*) AS orders,
           100.0 * SUM(CASE WHEN op.types_used = 1 AND op.only_type = 'credit_card' THEN 1 ELSE 0 END) / COUNT(*) AS pct_credit_card_only,
           100.0 * SUM(CASE WHEN op.types_used = 1 AND op.only_type = 'boleto'      THEN 1 ELSE 0 END) / COUNT(*) AS pct_boleto_only,
           100.0 * SUM(CASE WHEN op.types_used = 1 AND op.only_type = 'voucher'     THEN 1 ELSE 0 END) / COUNT(*) AS pct_voucher_only,
           100.0 * SUM(CASE WHEN op.types_used = 1 AND op.only_type = 'debit_card'  THEN 1 ELSE 0 END) / COUNT(*) AS pct_debit_card_only,
           100.0 * SUM(CASE WHEN op.types_used > 1 THEN 1 ELSE 0 END) / COUNT(*) AS pct_multiple_types,
           100.0 * SUM(CASE WHEN op.order_id IS NULL
                             OR (op.types_used = 1
                                 AND op.only_type NOT IN ('credit_card', 'boleto', 'voucher', 'debit_card'))
                            THEN 1 ELSE 0 END) / COUNT(*) AS pct_other
    FROM order_category AS oc
    JOIN top_categories AS t
      ON oc.category_english = t.category_english
    LEFT JOIN order_payment AS op
           ON oc.order_id = op.order_id
    GROUP BY oc.category_english
    ORDER BY orders DESC
"""

# ---------------------------------------------------------------
# Q9. Monthly revenue with running total and month-over-month growth
# Window functions: running SUM and LAG
# ---------------------------------------------------------------
QUERIES["9_monthly_revenue"] = """
    WITH monthly AS (
        SELECT DATE_TRUNC('month', o.order_purchase_timestamp) AS month_start,
               COUNT(DISTINCT o.order_id)                      AS orders,
               SUM(i.price)                                    AS revenue
        FROM order_items AS i
        JOIN orders AS o
          ON i.order_id = o.order_id
        WHERE o.order_status = 'delivered'
        GROUP BY DATE_TRUNC('month', o.order_purchase_timestamp)
    )
    SELECT STRFTIME(month_start, '%Y-%m')                       AS month,
           orders,
           ROUND(revenue, 2)                                    AS revenue,
           ROUND(SUM(revenue) OVER (ORDER BY month_start), 2)   AS running_revenue,
           CASE
               WHEN LAG(month_start) OVER (ORDER BY month_start) = month_start - INTERVAL 1 MONTH
                AND LAG(orders) OVER (ORDER BY month_start) >= 100
               THEN ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY month_start))
                          / LAG(revenue) OVER (ORDER BY month_start), 2)
           END                                                  AS mom_growth_pct
    FROM monthly
    ORDER BY month_start
"""

# ---------------------------------------------------------------
# Q10. One-time vs repeat customers, using customer_unique_id (the real person, not customer_id)
# Joins: orders -> order_items (order value) and orders -> customers (unique id)
# ---------------------------------------------------------------
QUERIES["10_repeat_vs_one_time_customers"] = """
    WITH order_value AS (
        SELECT o.order_id,
               c.customer_unique_id,
               SUM(i.price) AS order_revenue
        FROM orders AS o
        JOIN order_items AS i
          ON o.order_id = i.order_id
        JOIN customers AS c
          ON o.customer_id = c.customer_id
        WHERE o.order_status = 'delivered'
        GROUP BY o.order_id, c.customer_unique_id
    ),
    per_customer AS (
        SELECT customer_unique_id,
               COUNT(*)           AS orders,
               SUM(order_revenue) AS revenue
        FROM order_value
        GROUP BY customer_unique_id
    )
    SELECT CASE WHEN orders = 1 THEN 'one-time' ELSE 'repeat' END AS customer_type,
           COUNT(*)                                             AS customers,
           CAST(SUM(orders) AS BIGINT)                          AS orders,
           ROUND(SUM(revenue), 2)                               AS revenue,
           ROUND(100.0 * SUM(revenue) / SUM(SUM(revenue)) OVER (), 2) AS pct_of_revenue,
           ROUND(SUM(revenue) / COUNT(*), 2)                    AS revenue_per_customer
    FROM per_customer
    GROUP BY 1
    ORDER BY customer_type
"""

# ---------------------------------------------------------------
# Run every question and print the top rows
# ---------------------------------------------------------------
for name, sql in QUERIES.items():
    rows = PREVIEW_ROWS[name]
    print(f"\n=== {name} (top {rows}) ===")
    show(con, f"SELECT * FROM ({sql}) LIMIT {rows}")

# ---------------------------------------------------------------
# Reconciliation: every question that splits total revenue must add back to total delivered item revenue
# ---------------------------------------------------------------
RECONCILE = [
    "1_revenue_by_category",
    "2_top_sellers",
    "3_revenue_by_customer_state",
    "9_monthly_revenue",
    "10_repeat_vs_one_time_customers",
]

for name in RECONCILE:
    print(f"\n=== {name} reconciliation ===")
    show(con, f"""
        SELECT COUNT(*)               AS result_rows,
               ROUND(SUM(revenue), 2) AS query_total,
               ({DELIVERED_TOTAL_SQL}) AS delivered_total
        FROM ({QUERIES[name]})
    """)

# ---------------------------------------------------------------
# Summary sheet: headline figures taken from the question results above, so they can't drift out of sync
# ---------------------------------------------------------------
SUMMARY_SQL = f"""
    SELECT 'Total delivered item revenue (BRL)' AS metric,
           CAST(({DELIVERED_TOTAL_SQL}) AS DOUBLE) AS value,
           'Delivered orders only, item price excluding freight' AS detail
    UNION ALL
    SELECT 'Top category share of revenue (%)',
           CAST(pct_of_revenue AS DOUBLE),
           CAST(category_english AS VARCHAR)
    FROM ({QUERIES['1_revenue_by_category']})
    WHERE rnk = 1
    UNION ALL
    SELECT 'Top 5 categories share of revenue (%)',
           CAST(cumulative_pct AS DOUBLE),
           'Ranked by revenue'
    FROM ({QUERIES['1_revenue_by_category']})
    WHERE rnk = 5
    UNION ALL
    SELECT 'Top 10 sellers share of revenue (%)',
           CAST(cumulative_pct AS DOUBLE),
           'Ranked by revenue'
    FROM ({QUERIES['2_top_sellers']})
    WHERE rnk = 10
    UNION ALL
    SELECT 'Top customer state share of revenue (%)',
           CAST(pct_of_revenue AS DOUBLE),
           CAST(customer_state AS VARCHAR)
    FROM ({QUERIES['3_revenue_by_customer_state']})
    WHERE rnk = 1
    UNION ALL
    SELECT 'Repeat customers share of revenue (%)',
           CAST(pct_of_revenue AS DOUBLE),
           'Customers with 2 or more delivered orders'
    FROM ({QUERIES['10_repeat_vs_one_time_customers']})
    WHERE customer_type = 'repeat'
    UNION ALL
    SELECT 'Peak month revenue (BRL)',
           CAST(revenue AS DOUBLE),
           CAST(month AS VARCHAR)
    FROM (SELECT * FROM ({QUERIES['9_monthly_revenue']}) ORDER BY revenue DESC LIMIT 1)
"""

print("\n=== Summary ===")
show(con, SUMMARY_SQL)

# ---------------------------------------------------------------
# Excel export: Summary first, then one sheet per question (full results, not just the preview rows)
# ---------------------------------------------------------------
OUTPUT_DIR.mkdir(exist_ok=True)
out_path = OUTPUT_DIR / "olist_analysis.xlsx"
export_to_excel(con, {"Summary": SUMMARY_SQL, **QUERIES}, out_path)
print(f"\nExcel file written to {out_path}")

con.close()
