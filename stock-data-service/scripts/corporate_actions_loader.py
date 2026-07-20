"""
corporate_actions_loader.py
Fetches corporate actions (dividends, splits, bonuses, rights) from NSE and loads into corporate_actions table.

Requirements:
    pip install requests psycopg2-binary

Usage:
    python corporate_actions_loader.py
    python corporate_actions_loader.py --from 2015-01-01 --to 2026-04-09
"""

import argparse
import json
import os
import time
import psycopg2
from psycopg2.extras import execute_batch
import requests
from datetime import date, timedelta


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

BASE_URL = "https://www.nseindia.com"

# NSE action purpose strings → normalized action_type
ACTION_TYPE_MAP = {
    "dividend"  : "DIVIDEND",
    "div"       : "DIVIDEND",
    "interim"   : "DIVIDEND",
    "final"     : "DIVIDEND",
    "split"     : "SPLIT",
    "sub-division": "SPLIT",
    "bonus"     : "BONUS",
    "rights"    : "RIGHTS",
}

def normalize_action_type(purpose: str) -> str:
    p = purpose.lower()
    for key, val in ACTION_TYPE_MAP.items():
        if key in p:
            return val
    return "OTHER"


def make_session():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Accept"    : "application/json",
        "Referer"   : "https://www.nseindia.com",
    })
    # Hit homepage first to get cookies
    session.get(f"{BASE_URL}/", timeout=10)
    time.sleep(1)
    return session


def fetch_corporate_actions(session, from_date: str, to_date: str):
    """
    Fetch from NSE corporate actions API.
    from_date / to_date: 'dd-mm-yyyy' format (NSE convention)
    """
    url = f"{BASE_URL}/api/corporates-corporateActions"
    params = {
        "index"    : "equities",
        "from_date": from_date,
        "to_date"  : to_date,
    }
    resp = session.get(url, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_isin_to_stock_id(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT isin, id FROM stocks")
        return dict(cur.fetchall())


UPSERT_SQL = """
INSERT INTO corporate_actions (stock_id, action_type, ex_date, record_date, details)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (stock_id, action_type, ex_date) DO UPDATE SET
    record_date = EXCLUDED.record_date,
    details     = EXCLUDED.details
"""


def load_actions(conn, rows):
    with conn.cursor() as cur:
        execute_batch(cur, UPSERT_SQL, rows)
    conn.commit()


def parse_date(s):
    """Parse dd-MMM-yyyy (e.g. '08-Apr-2026') → date object."""
    if not s or s.strip() == "-":
        return None
    try:
        return date.fromisoformat(s)   # handles yyyy-mm-dd too
    except ValueError:
        pass
    try:
        from datetime import datetime
        return datetime.strptime(s.strip(), "%d-%b-%Y").date()
    except ValueError:
        return None


def chunk_date_range(start: date, end: date, days=90):
    """Split a large date range into chunks to avoid NSE response limits."""
    chunks = []
    cur = start
    while cur <= end:
        chunk_end = min(cur + timedelta(days=days - 1), end)
        chunks.append((cur, chunk_end))
        cur = chunk_end + timedelta(days=1)
    return chunks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="from_date", default="2015-01-01", help="Start date yyyy-mm-dd")
    parser.add_argument("--to",   dest="to_date",   default=str(date.today()), help="End date yyyy-mm-dd")
    args = parser.parse_args()

    start = date.fromisoformat(args.from_date)
    end   = date.fromisoformat(args.to_date)

    conn          = psycopg2.connect(**DB_CONFIG)
    isin_to_stock_id = get_isin_to_stock_id(conn)
    session       = make_session()

    chunks = chunk_date_range(start, end, days=90)
    print(f"Fetching corporate actions from {start} to {end} in {len(chunks)} chunks...")

    total_inserted = 0
    total_skipped  = 0

    for chunk_start, chunk_end in chunks:
        from_str = chunk_start.strftime("%d-%m-%Y")
        to_str   = chunk_end.strftime("%d-%m-%Y")
        print(f"  Fetching {from_str} → {to_str} ...", end=" ", flush=True)

        try:
            data = fetch_corporate_actions(session, from_str, to_str)
        except Exception as e:
            print(f"ERROR: {e} — retrying after 5s")
            time.sleep(5)
            session = make_session()
            try:
                data = fetch_corporate_actions(session, from_str, to_str)
            except Exception as e2:
                print(f"Failed again: {e2}, skipping chunk")
                continue

        rows = []
        for item in data:
            isin        = (item.get("isin") or "").strip()
            subject     = (item.get("subject") or "").strip()
            ex_date_str = (item.get("exDate") or "").strip()

            if not isin or not subject or not ex_date_str:
                continue
            stock_id = isin_to_stock_id.get(isin)
            if stock_id is None:
                total_skipped += 1
                continue

            ex_date     = parse_date(ex_date_str)
            record_date = parse_date(item.get("recDate") or "")
            action_type = normalize_action_type(subject)

            # Store raw fields in JSONB details
            details = json.dumps({
                "subject"   : subject,
                "symbol"    : item.get("symbol", ""),
                "series"    : item.get("series", ""),
                "faceValue" : item.get("faceVal", ""),
            })

            if not ex_date:
                continue

            rows.append((stock_id, action_type, ex_date, record_date, details))

        if rows:
            load_actions(conn, rows)
            total_inserted += len(rows)

        print(f"{len(rows)} rows")
        time.sleep(1)

    conn.close()
    print(f"\nDone. Inserted/updated={total_inserted}  Skipped(no ISIN)={total_skipped}")


if __name__ == "__main__":
    main()
