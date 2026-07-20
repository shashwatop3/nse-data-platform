import os
import zipfile
import io
import pandas as pd
import psycopg2
from psycopg2.extras import execute_batch


def load_env():
    """Load key=value pairs from stock-data-service/.env."""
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

# Bhav Copy column → daily_prices column mapping
COL_MAP = {
    'ISIN'       : 'isin',
    'BizDt'      : 'date',
    'OpnPric'    : 'open',
    'HghPric'    : 'high',
    'LwPric'     : 'low',
    'ClsPric'    : 'close',
    'TtlTradgVol': 'volume',
}


def parse_bhav_copy(source):
    """
    Parse a Bhav Copy CSV from a file path or zip file path.
    Returns a cleaned DataFrame with only EQ series rows.
    """
    if isinstance(source, str) and source.endswith('.zip'):
        with zipfile.ZipFile(source) as z:
            with z.open(z.namelist()[0]) as f:
                df = pd.read_csv(f)
    elif isinstance(source, (str, io.IOBase)):
        df = pd.read_csv(source)
    else:
        raise ValueError(f"Unsupported source type: {type(source)}")

    # Handle both new and old NSE Bhav Copy formats
    if 'SctySrs' in df.columns:
        # New format (2024+)
        df = df[df['SctySrs'] == 'EQ'].copy()
        df = df[list(COL_MAP.keys())].rename(columns=COL_MAP)
    else:
        # Old format (pre-2024): SYMBOL, SERIES, OPEN, HIGH, LOW, CLOSE, TOTTRDQTY, TIMESTAMP, ISIN
        df = df[df['SERIES'] == 'EQ'].copy()
        df = df[['ISIN', 'TIMESTAMP', 'OPEN', 'HIGH', 'LOW', 'CLOSE', 'TOTTRDQTY']].rename(columns={
            'ISIN'      : 'isin',
            'TIMESTAMP' : 'date',
            'OPEN'      : 'open',
            'HIGH'      : 'high',
            'LOW'       : 'low',
            'CLOSE'     : 'close',
            'TOTTRDQTY' : 'volume',
        })

    # Type cleanup
    df['date']   = pd.to_datetime(df['date'], errors='coerce').dt.date
    df['open']   = pd.to_numeric(df['open'],   errors='coerce')
    df['high']   = pd.to_numeric(df['high'],   errors='coerce')
    df['low']    = pd.to_numeric(df['low'],    errors='coerce')
    df['close']  = pd.to_numeric(df['close'],  errors='coerce')
    df['volume'] = pd.to_numeric(df['volume'], errors='coerce').astype('Int64')

    # Drop rows missing ISIN or date
    df = df.dropna(subset=['isin', 'date'])

    return df


def load_bhav_copy(source):
    """
    Load a single Bhav Copy file (CSV or ZIP) into daily_prices.
    Skips rows whose ISIN doesn't exist in the stocks table.
    Uses upsert so it's safe to re-run.
    """
    print(f"Parsing: {source}")
    df = parse_bhav_copy(source)
    print(f"  EQ rows after parse: {len(df)}")

    conn = psycopg2.connect(**DB_CONFIG)
    cur  = conn.cursor()

    # Map ISIN -> stock_id (daily_prices is keyed by stock_id, not isin)
    cur.execute("SELECT isin, id FROM stocks")
    isin_to_stock_id = dict(cur.fetchall())
    df['stock_id'] = df['isin'].map(isin_to_stock_id)
    before = len(df)
    df = df.dropna(subset=['stock_id'])
    df['stock_id'] = df['stock_id'].astype(int)
    skipped = before - len(df)
    if skipped:
        print(f"  Skipped {skipped} rows (ISIN not in stocks table)")

    insert_sql = """
        INSERT INTO daily_prices (stock_id, date, open, high, low, close, volume)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (stock_id, date) DO UPDATE SET
            open   = EXCLUDED.open,
            high   = EXCLUDED.high,
            low    = EXCLUDED.low,
            close  = EXCLUDED.close,
            volume = EXCLUDED.volume
    """

    records = [
        (
            row['stock_id'],
            row['date'],
            row['open']   if pd.notna(row['open'])   else None,
            row['high']   if pd.notna(row['high'])   else None,
            row['low']    if pd.notna(row['low'])     else None,
            row['close']  if pd.notna(row['close'])  else None,
            row['volume'] if pd.notna(row['volume']) else None,
        )
        for _, row in df.iterrows()
    ]

    inserted = False
    try:
        execute_batch(cur, insert_sql, records, page_size=500)
        conn.commit()
        print(f"  Inserted/updated {len(records)} rows.")
        inserted = True
    except Exception as e:
        conn.rollback()
        print(f"  Error: {e}")
    finally:
        cur.close()
        conn.close()

    # Delete file only after successful insert
    if inserted and isinstance(source, str) and os.path.isfile(source):
        os.remove(source)
        print(f"  Deleted: {os.path.basename(source)}")


def load_directory(directory):
    """
    Load all Bhav Copy CSVs and ZIPs from a directory.
    Useful for bulk historical backfill.
    """
    files = sorted([
        f for f in os.listdir(directory)
        if (f.startswith('BhavCopy') or f.startswith('cm')) and (f.endswith('.csv') or f.endswith('.zip'))
    ])

    print(f"Found {len(files)} Bhav Copy files in {directory}\n")

    for i, fname in enumerate(files, 1):
        path = os.path.join(directory, fname)
        print(f"[{i}/{len(files)}] {fname}")
        load_bhav_copy(path)
        print()

    # Final count
    conn = psycopg2.connect(**DB_CONFIG)
    cur  = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM daily_prices")
    count = cur.fetchone()[0]
    cur.close()
    conn.close()
    print(f"Total rows in daily_prices: {count}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if os.path.isdir(arg):
            # Load all files in directory
            load_directory(arg)
        else:
            # Load single file
            load_bhav_copy(arg)
    else:
        # Default: load the sample file in this directory
        sample = "BhavCopy_NSE_CM_0_0_0_20250328_F_0000.csv"
        if os.path.exists(sample):
            load_bhav_copy(sample)
        else:
            print("Usage:")
            print("  python bhav_loader.py <file.csv>        # single file")
            print("  python bhav_loader.py <file.zip>        # single zip")
            print("  python bhav_loader.py <directory/>      # bulk load all files")
