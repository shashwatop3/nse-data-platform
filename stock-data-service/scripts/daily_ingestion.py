"""
daily_ingestion.py
Daily market data refresh — runs two jobs:
  1. NSE Bhav Copy  → upserts daily_prices (OHLCV for all EQ stocks)
  2. Screener overview refresh → updates stocks table with live price, PE,
     market cap, 52w high/low, dividend yield, ROCE, ROE for all active stocks

Designed to be called by macOS crontab at 6:30 PM IST on weekdays.

Setup (run once):
    crontab -e
    Add this line:
    30 18 * * 1-5 /usr/bin/python3 /path/to/daily_ingestion.py >> /tmp/bloomberg_ingestion.log 2>&1

Usage:
    python daily_ingestion.py              # today's date, full run
    python daily_ingestion.py 2026-04-07   # specific date
    python daily_ingestion.py --skip-screener  # bhav copy only (faster)
"""

import sys
import io
import os
import zipfile
import time
import requests
import psycopg2
from psycopg2.extras import execute_batch
from datetime import date, datetime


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

NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer"   : "https://www.nseindia.com",
    "Accept"    : "*/*",
}

SCREENER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept"    : "application/json",
    "Referer"   : "https://www.screener.in/",
}

PRICE_UPSERT_SQL = """
INSERT INTO daily_prices (stock_id, date, open, high, low, close, volume)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (stock_id, date) DO UPDATE SET
    open   = EXCLUDED.open,
    high   = EXCLUDED.high,
    low    = EXCLUDED.low,
    close  = EXCLUDED.close,
    volume = EXCLUDED.volume
"""

STOCK_OVERVIEW_SQL = """
UPDATE stocks SET
    market_cap    = %s,
    current_price = %s,
    high_52w      = %s,
    low_52w       = %s,
    stock_pe      = %s,
    book_value    = %s,
    dividend_yield= %s,
    roce          = %s,
    roe           = %s,
    face_value    = %s,
    updated_at    = NOW()
WHERE isin = %s
"""


# ── Job 1: NSE Bhav Copy ──────────────────────────────────────────────────────

def fetch_bhav_copy(target_date: date) -> bytes:
    date_str = target_date.strftime("%Y%m%d")
    url = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"
    session = requests.Session()
    session.headers.update(NSE_HEADERS)
    session.get("https://www.nseindia.com/", timeout=10)
    resp = session.get(url, timeout=30)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.content


def parse_csv(zip_bytes: bytes) -> list:
    rows = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        with zf.open(zf.namelist()[0]) as f:
            lines = f.read().decode("utf-8").splitlines()
    for line in lines[1:]:
        if line.strip():
            rows.append(line.split(","))
    return rows


def get_all_stocks(conn) -> list:
    """Returns [(isin, symbol, screener_slug)] for all active stocks. slug may be None."""
    with conn.cursor() as cur:
        cur.execute("SELECT isin, symbol, screener_slug FROM stocks WHERE is_active = true")
        return cur.fetchall()


def get_isin_to_stock_id(conn) -> dict:
    """Returns {isin: stock_id} for all active stocks."""
    with conn.cursor() as cur:
        cur.execute("SELECT isin, id FROM stocks WHERE is_active = true")
        return {row[0]: row[1] for row in cur.fetchall()}


def run_bhav_copy(conn, target_date: date):
    log(f"── Job 1: NSE Bhav Copy for {target_date} ──")
    zip_bytes = fetch_bhav_copy(target_date)
    if zip_bytes is None:
        log(f"No data for {target_date} — market holiday. Skipping.")
        return False  # confirmed: no data exists for this date

    rows = parse_csv(zip_bytes)
    log(f"Fetched {len(rows)} rows from Bhav Copy.")
    # implicit return True (got data)

    isin_to_id = get_isin_to_stock_id(conn)

    batch = []
    for cols in rows:
        try:
            isin    = cols[6].strip()
            series  = cols[8].strip()
            stock_id = isin_to_id.get(isin)
            if series != "EQ" or stock_id is None:
                continue
            batch.append((
                stock_id, target_date,
                float(cols[14]), float(cols[15]),
                float(cols[16]), float(cols[17]),
                int(cols[24]),
            ))
        except (IndexError, ValueError):
            continue

    with conn.cursor() as cur:
        execute_batch(cur, PRICE_UPSERT_SQL, batch)
    conn.commit()
    log(f"Inserted/updated {len(batch)} price rows for {target_date}.")


# ── Job 2: Screener overview refresh ─────────────────────────────────────────

def parse_num(val):
    if val is None:
        return None
    s = str(val).replace(",", "").replace("%", "").replace("₹", "").strip()
    if not s or s in ("-", "--", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fetch_screener_overview(session, symbol, slug=None):
    """
    Fetch screener API using slug (preferred) or symbol fallback.
    Slug is the screener URL path e.g. 'reliance-industries'.
    If slug not known, uses symbol directly (works for many companies).
    """
    identifiers = []
    if slug and "-" in slug:
        identifiers.append(slug)
    identifiers.append(symbol)   # fallback: some NSE symbols work directly

    for ident in identifiers:
        for consolidated in (True, False):
            suffix = "consolidated/" if consolidated else ""
            url = f"https://www.screener.in/api/company/{ident}/{suffix}"
            try:
                resp = session.get(url, timeout=15)
                if resp.status_code == 429:
                    time.sleep(10)
                    resp = session.get(url, timeout=15)
                if resp.status_code == 404:
                    continue
                resp.raise_for_status()
                return resp.json()
            except Exception:
                continue
    return None


def extract_top_ratios(data):
    """Extract top_ratios list into a flat dict keyed by lowercased name."""
    return {
        r["name"].strip().lower(): r.get("value", "")
        for r in data.get("top_ratios", [])
        if isinstance(r, dict)
    }


def run_screener_overview(conn, stocks: list, delay: float = 2.0):
    """
    Refresh screener overview fields for all active stocks.
    stocks: [(isin, symbol, slug)]
    """
    log(f"── Job 2: Screener overview refresh for {len(stocks)} stocks ──")
    session = requests.Session()
    session.headers.update(SCREENER_HEADERS)
    # Warm up cookies
    try:
        session.get("https://www.screener.in/", timeout=10)
        time.sleep(1)
    except Exception:
        pass

    ok = skipped = errors = 0

    for i, (isin, symbol, slug) in enumerate(stocks, 1):
        try:
            data = fetch_screener_overview(session, symbol, slug=slug)
            if data is None:
                skipped += 1
                continue

            ratios = extract_top_ratios(data)

            def r(key):
                return parse_num(ratios.get(key))

            with conn.cursor() as cur:
                cur.execute(STOCK_OVERVIEW_SQL, (
                    r("market cap"),
                    r("current price"),
                    r("52 week high"),
                    r("52 week low"),
                    r("stock p/e"),
                    r("book value"),
                    r("dividend yield"),
                    r("roce"),
                    r("roe"),
                    r("face value"),
                    isin,
                ))
            conn.commit()
            ok += 1

        except Exception as e:
            errors += 1
            try:
                conn.rollback()
            except Exception:
                pass
            log(f"  [{i}/{len(stocks)}] {symbol} — ERROR: {e}")

        if i % 100 == 0:
            log(f"  Progress: {i}/{len(stocks)}  OK={ok}  Skipped={skipped}  Errors={errors}")

        if i < len(stocks):
            time.sleep(delay)

    log(f"Screener refresh done. OK={ok}  Skipped={skipped}  Errors={errors}")


# ── Helpers ───────────────────────────────────────────────────────────────────

LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ingestion.log")


def log(msg):
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] [daily_ingestion] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    args = sys.argv[1:]

    # Parse flags
    skip_screener = "--skip-screener" in args
    date_args     = [a for a in args if not a.startswith("--")]

    target = date.fromisoformat(date_args[0]) if date_args else date.today()

    log(f"Starting daily ingestion for {target}")
    conn = psycopg2.connect(**DB_CONFIG)

    # Job 1: Bhav Copy
    run_bhav_copy(conn, target)

    # Job 2: Screener overview (skip on holidays to save time — already skipped if no bhav data)
    if not skip_screener:
        stocks = get_all_stocks(conn)
        run_screener_overview(conn, stocks, delay=1.0)

    conn.close()
    log("Daily ingestion complete.")
