import os
import pandas as pd
import psycopg2
from psycopg2.extras import execute_batch


def load_env():
    env  = {}
    here = os.path.abspath(os.path.dirname(__file__))
    for _ in range(12):
        candidate = os.path.join(here, ".env")
        if os.path.isfile(candidate) and "stock-data-service" in here:
            with open(candidate) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, _, v = line.partition("=")
                        env[k.strip()] = v.strip()
            break
        here = os.path.dirname(here)
    return env


_ENV = load_env()

DB_CONFIG = {
    "host"    : "localhost",
    "port"    : 5432,
    "dbname"  : "bloomberg_lite",
    "user"    : _ENV.get("DB_USER", "admin"),
    "password": _ENV.get("DB_PASSWORD", ""),
}

def load_stocks(csv_path="stock_master_full.csv"):
    print(f"Loading stocks from {csv_path}...")

    df = pd.read_csv(csv_path)

    # Drop rows with no ISIN or symbol
    before = len(df)
    df = df.dropna(subset=['isin', 'symbol'])
    print(f"Dropped {before - len(df)} empty rows. Remaining: {len(df)}")

    # Clean up
    df['listing_date'] = pd.to_datetime(df['listing_date'], errors='coerce').dt.date
    df['is_fno']       = df['is_fno'].astype(bool)
    df['is_active']    = df['is_active'].astype(bool)
    df['sector']       = None  # null for now
    df                 = df.where(pd.notnull(df), None)  # replace NaN with None

    print(f"Total stocks to insert: {len(df)}")

    conn = psycopg2.connect(**DB_CONFIG)
    cur  = conn.cursor()

    insert_sql = """
                 INSERT INTO stocks (isin, symbol, company_name, sector, industry, listing_date, is_fno, is_active)
                 VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                     ON CONFLICT (isin) DO UPDATE SET
                     symbol       = EXCLUDED.symbol,
                                               company_name = EXCLUDED.company_name,
                                               industry     = EXCLUDED.industry,
                                               listing_date = EXCLUDED.listing_date,
                                               is_fno       = EXCLUDED.is_fno,
                                               is_active    = EXCLUDED.is_active,
                                               updated_at   = NOW() \
                 """

    records = [
        (
            row['isin'],
            row['symbol'],
            row['company_name'],
            row['sector'],
            row['industry'],
            row['listing_date'],
            row['is_fno'],
            row['is_active'],
        )
        for _, row in df.iterrows()
    ]

    try:
        execute_batch(cur, insert_sql, records, page_size=100)
        conn.commit()
        print(f"Successfully inserted/updated {len(records)} stocks.")

    except Exception as e:
        conn.rollback()
        print(f"Error: {e}")

    finally:
        cur.close()
        conn.close()

    # Verify
    conn = psycopg2.connect(**DB_CONFIG)
    cur  = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM stocks")
    count = cur.fetchone()[0]
    cur.close()
    conn.close()
    print(f"Stocks in DB: {count}")

if __name__ == "__main__":
    load_stocks()