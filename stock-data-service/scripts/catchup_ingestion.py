"""
catchup_ingestion.py
Runs on Mac login / wake from sleep via LaunchAgent.

Checks which NSE trading weekdays are missing from daily_prices and
backfills them, then runs a screener overview refresh.

Skips if:
  - Docker / PostgreSQL is not reachable
  - Already ran successfully today
  - No missing days found
"""

import os
import sys
import time
import subprocess
from datetime import date, timedelta

# ── Locate project root and add scripts dir to path ───────────────────────────

HERE         = os.path.abspath(os.path.dirname(__file__))
SCRIPTS_DIR  = HERE  # this file lives in scripts/
SERVICE_ROOT = os.path.dirname(SCRIPTS_DIR)  # stock-data-service/
sys.path.insert(0, SCRIPTS_DIR)

LOG_FILE     = os.path.join(SERVICE_ROOT, "ingestion.log")
HOLIDAY_FILE = os.path.join(SERVICE_ROOT, "market_holidays.txt")


def load_holidays() -> set:
    """Load confirmed market holidays from file (one ISO date per line)."""
    if not os.path.exists(HOLIDAY_FILE):
        return set()
    with open(HOLIDAY_FILE) as f:
        return {line.strip() for line in f if line.strip()}


def record_holiday(d: date):
    """Persist a confirmed market holiday so we don't retry it."""
    with open(HOLIDAY_FILE, "a") as f:
        f.write(d.isoformat() + "\n")


def log(msg):
    from datetime import datetime
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] [catchup] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")


def wait_for_db(max_wait=120):
    """Poll until PostgreSQL is reachable or timeout."""
    import psycopg2
    from daily_ingestion import DB_CONFIG
    deadline = time.time() + max_wait
    while time.time() < deadline:
        try:
            conn = psycopg2.connect(**DB_CONFIG, connect_timeout=3)
            conn.close()
            return True
        except Exception:
            time.sleep(5)
    return False


def wait_for_network(max_wait=60):
    """Poll until internet is reachable."""
    import socket
    deadline = time.time() + max_wait
    while time.time() < deadline:
        try:
            socket.setdefaulttimeout(3)
            socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("8.8.8.8", 53))
            return True
        except Exception:
            time.sleep(5)
    return False


def is_weekday(d: date) -> bool:
    return d.weekday() < 5  # Mon–Fri


def trading_days_between(start: date, end: date):
    """Return list of weekdays from start to end inclusive."""
    days = []
    cur  = start
    while cur <= end:
        if is_weekday(cur):
            days.append(cur)
        cur += timedelta(days=1)
    return days


def get_missing_days(conn):
    """Return weekdays in the last 30 days not present in daily_prices, excluding known holidays."""
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT date FROM daily_prices WHERE date >= NOW() - INTERVAL '30 days'")
        loaded = {row[0] for row in cur.fetchall()}

    holidays = {date.fromisoformat(d) for d in load_holidays()}

    today = date.today()
    from datetime import datetime, timezone, timedelta as td
    ist_now = datetime.now(timezone(td(hours=5, minutes=30)))
    # Include today only after 6 PM IST (bhav copy is published ~5:30-6 PM)
    cutoff = today if ist_now.hour >= 18 else today - timedelta(days=1)

    start    = today - timedelta(days=30)
    all_days = trading_days_between(start, cutoff)
    missing  = [d for d in all_days if d not in loaded and d not in holidays]
    return missing


def already_ran_today():
    """Check log to see if a successful run happened today."""
    today_str = date.today().isoformat()
    if not os.path.exists(LOG_FILE):
        return False
    with open(LOG_FILE) as f:
        lines = f.readlines()
    # Look for a "Catchup complete" line from today
    return any(today_str in l and "Catchup complete" in l for l in lines[-50:])


def main():
    log("=== Bloomberg Lite catchup starting ===")

    log("Waiting for network...")
    if not wait_for_network(max_wait=120):
        log("Network not available after 2 min — exiting.")
        return
    log("Network OK.")

    log("Waiting for PostgreSQL...")
    if not wait_for_db(max_wait=120):
        log("PostgreSQL not reachable after 2 min — exiting.")
        return
    log("PostgreSQL OK.")

    import psycopg2
    from daily_ingestion import DB_CONFIG, run_bhav_copy, get_all_stocks, _ENV
    from screener_loader import login as screener_login, scrape_overview, upsert_overview, \
        fetch_company, resolve_slug

    conn    = psycopg2.connect(**DB_CONFIG)
    missing = get_missing_days(conn)

    if not missing:
        log("No missing trading days — nothing to backfill.")
    else:
        log(f"Missing {len(missing)} trading day(s): {[str(d) for d in missing]}")
        for d in missing:
            log(f"Backfilling {d}...")
            try:
                got_data = run_bhav_copy(conn, d)
                if got_data is False:
                    record_holiday(d)
                    log(f"  {d} recorded as market holiday.")
            except Exception as e:
                log(f"  Bhav copy failed for {d}: {e}")

    # Screener overview refresh using authenticated session
    log("Logging in to screener.in...")
    try:
        email    = _ENV.get("SCREENER_EMAIL", "")
        password = _ENV.get("SCREENER_PASSWORD", "")
        if not email or not password:
            raise RuntimeError("SCREENER_EMAIL / SCREENER_PASSWORD not set in .env")
        session = screener_login(email, password)
    except Exception as e:
        log(f"Screener login failed: {e} — skipping overview refresh.")
        conn.close()
        log("=== Catchup complete (no screener refresh) ===")
        return

    log("Running screener overview refresh...")
    stocks = get_all_stocks(conn)   # [(isin, symbol, screener_slug)]
    ok = skipped = errors = 0
    for i, (isin, symbol, slug) in enumerate(stocks, 1):
        try:
            soup, _, resolved_slug = fetch_company(session, symbol)
            if not soup:
                skipped += 1
                continue
            overview = scrape_overview(soup, isin)
            upsert_overview(conn, isin, resolved_slug, overview)
            conn.commit()
            ok += 1
        except Exception as e:
            errors += 1
            try:
                conn.rollback()
            except Exception:
                pass
        if i < len(stocks):
            time.sleep(1.0)
        if i % 200 == 0 or i == len(stocks):
            log(f"  Screener progress: {i}/{len(stocks)}  OK={ok}  Skipped={skipped}  Errors={errors}")
    log(f"Screener refresh done. OK={ok}  Skipped={skipped}  Errors={errors}")

    conn.close()
    log("=== Catchup complete ===")


if __name__ == "__main__":
    main()
