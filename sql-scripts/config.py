# Shared settings for the Olist SQL project: file locations, the list of tables to load, and the database connection
from pathlib import Path
import duckdb

# This file sits in sql-scripts/, so the project root is one folder up
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "datasets"
OUTPUT_DIR = PROJECT_ROOT / "output"
DB_PATH = PROJECT_ROOT / "olist.duckdb"

# Table name in DuckDB -> CSV file name
# The geolocation file is left out on purpose (too large relative to the other tables;
# customers and sellers already carry city and state)
TABLES = {
    "customers":            "olist_customers_dataset.csv",
    "orders":               "olist_orders_dataset.csv",
    "order_items":          "olist_order_items_dataset.csv",
    "order_payments":       "olist_order_payments_dataset.csv",
    "order_reviews":        "olist_order_reviews_dataset.csv",
    "products":             "olist_products_dataset.csv",
    "sellers":              "olist_sellers_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}


def get_connection():
    # Opens the saved database file, creating it if it doesn't exist yet
    return duckdb.connect(str(DB_PATH))
