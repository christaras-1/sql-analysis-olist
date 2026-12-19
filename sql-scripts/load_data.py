# Loads the raw Olist CSV files into DuckDB tables and prints the row count of each
import sys
from config import DATA_DIR, TABLES, get_connection

# Check every expected file exists before loading anything
missing = [name for name in TABLES.values() if not (DATA_DIR / name).exists()]

if missing:
    print(f"Cannot load: {len(missing)} file(s) not found in {DATA_DIR}")
    for name in missing:
        print(f"  - {name}")
        print("Download the dataset from Kaggle (olistbr/brazilian-ecommerce) and unzip the CSVs into that folder (create it if it doesn't exist).")
    sys.exit(1)

con = get_connection()

for table_name, file_name in TABLES.items():
    csv_path = DATA_DIR / file_name
    con.execute(
        f"CREATE OR REPLACE TABLE {table_name} AS "
        f"SELECT * FROM read_csv_auto('{csv_path.as_posix()}')"
    )
    row_count = con.sql(f"SELECT COUNT(*) FROM {table_name}").fetchall()[0][0]
    print(f"{table_name}: {row_count:,} rows")

con.close()
