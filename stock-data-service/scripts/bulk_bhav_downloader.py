import os
import time
import requests
import zipfile
import io
from datetime import date, timedelta

HEADERS = {
    "User-Agent"                : "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept"                    : "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language"           : "en-US,en;q=0.9",
    "Accept-Encoding"           : "gzip, deflate, br",
    "Connection"                : "keep-alive",
    "Upgrade-Insecure-Requests" : "1",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

OUTPUT_DIR = "bhav_copies"


def init_session():
    print("Initializing NSE session...")
    # Hit homepage first to get cookies
    SESSION.get("https://www.nseindia.com", timeout=15)
    time.sleep(3)
    # Hit the archives page to warm up the session for archive downloads
    SESSION.get("https://nsearchives.nseindia.com/content/cm/", timeout=15)
    time.sleep(2)
    print("Session ready.\n")


def date_range(start: date, end: date):
    """Yield each date from start to end inclusive."""
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def _build_urls(trade_date: date):
    """
    NSE uses two different URL formats depending on the date:
    - New format (2025+): nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_*
    - Old format (pre-2025): archives.nseindia.com/content/historical/EQUITIES/YYYY/MON/cmDDMONYYYYbhav.csv.zip
    Returns a list of URLs to try in order.
    """
    date_str  = trade_date.strftime("%Y%m%d")
    new_url   = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"

    month_str = trade_date.strftime("%b").upper()          # JAN, FEB, ...
    day_str   = trade_date.strftime("%d")                  # 02, 15, ...
    year_str  = trade_date.strftime("%Y")
    old_fname = f"cm{day_str}{month_str}{year_str}bhav.csv.zip"
    old_url   = f"https://archives.nseindia.com/content/historical/EQUITIES/{year_str}/{month_str}/{old_fname}"

    if trade_date.year >= 2025:
        return [(new_url, f"BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip")]
    else:
        # Try old format first, fall back to new
        return [
            (old_url, old_fname),
            (new_url, f"BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"),
        ]


def download_bhav_copy(trade_date: date, output_dir: str) -> bool:
    """
    Download the Bhav Copy ZIP for a given date.
    Returns True if downloaded, False if skipped (holiday/weekend/already exists).
    """
    date_str  = trade_date.strftime("%Y%m%d")
    urls      = _build_urls(trade_date)

    # Skip if any version already downloaded
    for _, filename in urls:
        if os.path.exists(os.path.join(output_dir, filename)):
            return False

    # Skip weekends
    if trade_date.weekday() >= 5:
        return False

    for url, filename in urls:
        out_path = os.path.join(output_dir, filename)
        try:
            response = SESSION.get(url, timeout=30)

            if response.status_code == 200:
                try:
                    zipfile.ZipFile(io.BytesIO(response.content))
                except zipfile.BadZipFile:
                    continue  # try next URL

                with open(out_path, 'wb') as f:
                    f.write(response.content)
                return True

            elif response.status_code == 404:
                continue  # try next URL format

            elif response.status_code == 401:
                print(f"  [{date_str}] Session expired — reinitializing...")
                init_session()
                continue

            elif response.status_code == 429:
                print(f"  [{date_str}] Rate limited — waiting 30s...")
                time.sleep(30)
                continue

        except requests.exceptions.Timeout:
            continue
        except requests.exceptions.ConnectionError:
            time.sleep(3)
            continue

    return False  # all URLs failed — likely a holiday


def bulk_download(start: date, end: date, output_dir: str = OUTPUT_DIR):
    os.makedirs(output_dir, exist_ok=True)

    total_days    = (end - start).days + 1
    downloaded    = 0
    skipped       = 0
    already_had   = 0

    print(f"Downloading Bhav Copies: {start} → {end}")
    print(f"Output directory: {os.path.abspath(output_dir)}\n")

    init_session()

    for i, trade_date in enumerate(date_range(start, end), 1):
        # Re-init session every 200 requests to avoid expiry
        if i > 1 and i % 200 == 0:
            print("  Refreshing NSE session...\n")
            init_session()

        date_str = trade_date.strftime("%Y%m%d")

        if trade_date.weekday() >= 5:
            skipped += 1
            continue

        # Check if any version of this date already downloaded
        already_exists = any(
            os.path.exists(os.path.join(output_dir, fname))
            for _, fname in _build_urls(trade_date)
        )
        if already_exists:
            already_had += 1
            continue

        print(f"  [{date_str}] Fetching...", end=" ", flush=True)
        success = download_bhav_copy(trade_date, output_dir)
        if success:
            downloaded += 1
            print(f"Downloaded ✓  ({downloaded} new so far)")
        else:
            print(f"Skipped (holiday/error)")
            skipped += 1

        # Polite delay — NSE blocks aggressive scrapers
        time.sleep(0.8)

    print(f"\n--- Done ---")
    print(f"Downloaded : {downloaded}")
    print(f"Already had: {already_had}")
    print(f"Skipped    : {skipped} (weekends + holidays)")
    print(f"Saved to   : {os.path.abspath(output_dir)}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 3:
        start = date.fromisoformat(sys.argv[1])   # YYYY-MM-DD
        end   = date.fromisoformat(sys.argv[2])
    elif len(sys.argv) == 2:
        # Single date
        start = end = date.fromisoformat(sys.argv[1])
    else:
        # Default: 2019-01-01 to today
        start = date(2019, 1, 1)
        end   = date.today()

    bulk_download(start, end)
