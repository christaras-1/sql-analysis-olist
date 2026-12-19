# Profiles the raw Olist tables without changing them: previews, key uniqueness, the duplicate review investigation, 
# and product category coverage
from config import TABLES, get_connection
from helpers import show

con = get_connection()

# ---------------------------------------------------------------
# Step 1: Preview each table to check column names and spot columns that can be used for joins
# ---------------------------------------------------------------
PREVIEW_ROWS = 5

# Long free-text columns are left out of the previews so the output stays readable
PREVIEW_EXCLUDE = {
    "order_reviews": ["review_comment_title", "review_comment_message"],
}

for table_name in TABLES:
    exclude = PREVIEW_EXCLUDE.get(table_name)
    columns = f"* EXCLUDE ({', '.join(exclude)})" if exclude else "*"
    print(f"\n=== {table_name} ===")
    show(con, f"SELECT {columns} FROM {table_name} LIMIT {PREVIEW_ROWS}")

# ---------------------------------------------------------------
# Step 2: Test whether identifier columns are unique, repeat or contain nulls
# ---------------------------------------------------------------
KEYS = [
    ("orders", "order_id"),
    ("orders", "customer_id"),
    ("customers", "customer_id"),
    ("customers", "customer_unique_id"),
    ("products", "product_id"),
    ("sellers", "seller_id"),
    ("order_items", "order_id"),
    ("order_items", "product_id"),
    ("order_items", "seller_id"),
    ("order_payments", "order_id"),
    ("order_reviews", "review_id"),
    ("order_reviews", "order_id"),
]

key_queries = [
    f"""
    SELECT key_column,
           total_rows,
           distinct_values,
           total_rows - non_null      AS null_rows,
           non_null - distinct_values AS duplicate_rows,
           CASE
               WHEN total_rows - non_null > 0      THEN 'HAS NULLS'
               WHEN non_null - distinct_values > 0 THEN 'REPEATS'
               ELSE 'UNIQUE'
           END AS status
    FROM (
        SELECT '{t}.{c}'           AS key_column,
               COUNT(*)            AS total_rows,
               COUNT({c})          AS non_null,
               COUNT(DISTINCT {c}) AS distinct_values
        FROM {t}
    )
    """
    for t, c in KEYS
]

print("\n=== Key uniqueness check ===")
show(con, " UNION ALL ".join(key_queries))

# ---------------------------------------------------------------
# Step 3: Investigate repeated reviews (review_id repeats more often than order_id)
# ---------------------------------------------------------------
# A. Sample of repeated review_ids (comment text left out to keep it readable)
print("\n=== Sample of repeated review_ids ===")
show(con, """
    SELECT review_id,
           order_id,
           review_score,
           review_creation_date,
           review_answer_timestamp
    FROM order_reviews
    WHERE review_id IN (
        SELECT review_id
        FROM order_reviews
        GROUP BY review_id
        HAVING COUNT(*) > 1
        LIMIT 5
    )
    ORDER BY review_id, order_id
""")

# B. For repeated review_ids, how many different orders is each one attached to?
print("\n=== Orders per repeated review_id ===")
show(con, """
    SELECT orders_per_review_id,
           COUNT(*) AS review_ids
    FROM (
        SELECT review_id,
               COUNT(DISTINCT order_id) AS orders_per_review_id
        FROM order_reviews
        GROUP BY review_id
        HAVING COUNT(*) > 1
    )
    GROUP BY orders_per_review_id
    ORDER BY orders_per_review_id
""")

# C. Is the pair (review_id, order_id) unique?
print("\n=== Is (review_id, order_id) unique? ===")
show(con, """
    SELECT COUNT(*) AS total_rows,
           (SELECT COUNT(*)
            FROM (SELECT DISTINCT review_id, order_id FROM order_reviews)) AS distinct_pairs
    FROM order_reviews
""")

# D. Orders with more than one review row: how many, and do their scores differ?
print("\n=== Orders with several review rows ===")
show(con, """
    SELECT COUNT(*) AS orders_with_multiple_reviews,
           SUM(CASE WHEN min_score <> max_score THEN 1 ELSE 0 END) AS scores_differ,
           SUM(CASE WHEN min_score =  max_score THEN 1 ELSE 0 END) AS scores_identical
    FROM (
        SELECT order_id,
               MIN(review_score) AS min_score,
               MAX(review_score) AS max_score
        FROM order_reviews
        GROUP BY order_id
        HAVING COUNT(*) > 1
    )
""")

# E. A few of those orders, row by row
print("\n=== Sample of orders with several review rows ===")
show(con, """
    SELECT order_id,
           review_id,
           review_score,
           review_creation_date,
           review_answer_timestamp
    FROM order_reviews
    WHERE order_id IN (
        SELECT order_id
        FROM order_reviews
        GROUP BY order_id
        HAVING COUNT(*) > 1
        LIMIT 5
    )
    ORDER BY order_id, review_answer_timestamp
""")

# ---------------------------------------------------------------
# Step 4: Product categories - can every category name be translated to English?
# ---------------------------------------------------------------
# A. Summary of how products line up with the translation table
print("\n=== Product category coverage ===")
show(con, """
    SELECT COUNT(*) AS total_products,
           SUM(CASE WHEN p.product_category_name IS NULL THEN 1 ELSE 0 END) AS no_category,
           SUM(CASE WHEN p.product_category_name IS NOT NULL
                     AND t.product_category_name IS NULL THEN 1 ELSE 0 END) AS category_not_translated,
           SUM(CASE WHEN t.product_category_name IS NOT NULL THEN 1 ELSE 0 END) AS translated
    FROM products AS p
    LEFT JOIN category_translation AS t
           ON p.product_category_name = t.product_category_name
""")

# B. Which category names have no translation, and how many products use them?
print("\n=== Categories with no translation ===")
show(con, """
    SELECT p.product_category_name,
           COUNT(*) AS products
    FROM products AS p
    LEFT JOIN category_translation AS t
           ON p.product_category_name = t.product_category_name
    WHERE p.product_category_name IS NOT NULL
      AND t.product_category_name IS NULL
    GROUP BY p.product_category_name
    ORDER BY products DESC
""")

con.close()