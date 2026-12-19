# Builds the cleaned tables used for analysis. The raw tables are never modified.
#   reviews_clean  - one review per order
#   products_clean - adds an English category name, with no missing categories
from config import get_connection
from helpers import show

con = get_connection()

# ---------------------------------------------------------------
# reviews_clean: keep one review per order
# ---------------------------------------------------------------
# Some orders have more than one review row (a customer changed their mind or resubmitted),
# which would multiply rows when joined to orders. Rule: keep the review with the latest
# review_answer_timestamp, and break ties by review_id so the result is the same every run.
con.execute("""
    CREATE OR REPLACE TABLE reviews_clean AS
    SELECT * EXCLUDE (rn)
    FROM (
        SELECT *,
               ROW_NUMBER() OVER (
                   PARTITION BY order_id
                   ORDER BY review_answer_timestamp DESC, review_id
               ) AS rn
        FROM order_reviews
    )
    WHERE rn = 1
""")

# Expect total_rows = distinct_orders (one row per order)
print("\n=== reviews_clean check ===")
show(con, """
    SELECT COUNT(*)                 AS total_rows,
           COUNT(DISTINCT order_id) AS distinct_orders
    FROM reviews_clean
""")

# ---------------------------------------------------------------
# products_clean: add an English category name for every product
# ---------------------------------------------------------------
# Rules, in order:
#   1. No category at all             -> 'unknown'
#   2. Category found in translation  -> the English name from the translation table
#   3. Two categories missing from the translation table are mapped by hand
#      (pc_gamer, portateis_cozinha_e_preparadores_de_alimentos)
#   4. Anything else keeps its original name, so no category can end up empty
con.execute("""
    CREATE OR REPLACE TABLE products_clean AS
    SELECT p.*,
           CASE
               WHEN p.product_category_name IS NULL
                   THEN 'unknown'
               WHEN t.product_category_name_english IS NOT NULL
                   THEN t.product_category_name_english
               WHEN p.product_category_name = 'pc_gamer'
                   THEN 'pc_gamer'
               WHEN p.product_category_name = 'portateis_cozinha_e_preparadores_de_alimentos'
                   THEN 'portable_kitchen_and_food_preparers'
               ELSE p.product_category_name
           END AS category_english
    FROM products AS p
    LEFT JOIN category_translation AS t
           ON p.product_category_name = t.product_category_name
""")

# Expect total_rows = distinct_products = 32,951, null_categories = 0, unknown_products = 610
print("\n=== products_clean check ===")
show(con, """
    SELECT COUNT(*)                                                      AS total_rows,
           COUNT(DISTINCT product_id)                                    AS distinct_products,
           SUM(CASE WHEN category_english IS NULL THEN 1 ELSE 0 END)     AS null_categories,
           SUM(CASE WHEN category_english = 'unknown' THEN 1 ELSE 0 END) AS unknown_products
    FROM products_clean
""")

con.close()