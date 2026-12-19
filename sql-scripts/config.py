# Shared settings for the Olist SQL project: file locations, the list of tables to load, and the database connection
from pathlib import Path
import duckdb

# Folder this file sits in, used as the project root
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "datasets"
DB_PATH = BASE_DIR / "olist.duckdb"
OUTPUT_DIR = BASE_DIR / "output"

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