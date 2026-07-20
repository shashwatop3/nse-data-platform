import requests
import pandas as pd
import json
import time
import zipfile
import io
from datetime import datetime

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com",
}

session = requests.Session()
session.headers.update(HEADERS)

def init_session():
    print("Initializing NSE session...")
    session.get("https://www.nseindia.com", timeout=10)
    time.sleep(2)
    print("Session initialized.\n")

def fetch_bhav_copy(date_str):
    url = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"
    print(f"Fetching Bhav Copy for {date_str}...")

    response = session.get(url, timeout=30)

    if response.status_code == 200:
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            with z.open(z.namelist()[0]) as f:
                df = pd.read_csv(f)

        eq_df = df[df['SctySrs'] == 'EQ'].copy()
        print(f"Total rows: {len(df)} | EQ rows: {len(eq_df)}\n")
        return eq_df

    elif response.status_code == 404:
        print(f"404 — {date_str} is likely a holiday or weekend.")
        return None
    else:
        print(f"Failed: {response.status_code}")
        return None

def extract_stock_master(eq_df):
    stock_master = eq_df[['ISIN', 'TckrSymb', 'FinInstrmNm']].drop_duplicates(subset='ISIN').copy()
    stock_master.columns = ['isin', 'symbol', 'company_name']
    stock_master = stock_master.reset_index(drop=True)
    print(f"Unique stocks: {len(stock_master)}\n")
    return stock_master

def fetch_equity_details(symbol, retries=3):
    url = f"https://www.nseindia.com/api/quote-equity?symbol={symbol}"

    for attempt in range(retries):
        try:
            response = session.get(url, timeout=10)

            if response.status_code == 200:
                data = response.json()
                info = data.get('info', {})
                metadata = data.get('metadata', {})

                return {
                    'isin'        : info.get('isin'),
                    'symbol'      : info.get('symbol'),
                    'company_name': info.get('companyName'),
                    'industry'    : info.get('industry'),
                    'sector'      : None,   # NSE doesn't return real sector
                    'listing_date': info.get('listingDate'),
                    'is_fno'      : info.get('isFNOSec', False),
                    'is_active'   : not info.get('isDelisted', False),
                }

            elif response.status_code == 401:
                print(f"  Session expired — reinitializing...")
                init_session()
                continue

            elif response.status_code == 429:
                wait = (attempt + 1) * 5
                print(f"  Rate limited — waiting {wait}s...")
                time.sleep(wait)
                continue

            else:
                print(f"  [{symbol}] Failed: {response.status_code}")
                return None

        except requests.exceptions.Timeout:
            print(f"  [{symbol}] Timeout on attempt {attempt + 1}")
            time.sleep(2)
        except requests.exceptions.ConnectionError:
            print(f"  [{symbol}] Connection error on attempt {attempt + 1}")
            time.sleep(5)

    return None

def enrich_stock_master(stock_master, output_csv="stock_master_full.csv"):
    """
    Enrich all stocks with NSE details.
    Saves progress every 100 stocks so you don't lose work on failure.
    """
    symbols = stock_master['symbol'].tolist()
    total = len(symbols)
    enriched = []
    failed = []

    print(f"Enriching {total} stocks — estimated time: ~{total // 2} minutes\n")

    for i, symbol in enumerate(symbols):
        details = fetch_equity_details(symbol)

        if details:
            enriched.append(details)
        else:
            # Fallback to Bhav Copy data
            row = stock_master[stock_master['symbol'] == symbol].iloc[0]
            enriched.append({
                'isin'        : row['isin'],
                'symbol'      : row['symbol'],
                'company_name': row['company_name'],
                'industry'    : None,
                'sector'      : None,
                'listing_date': None,
                'is_fno'      : False,
                'is_active'   : True,
            })
            failed.append(symbol)

        # Progress update every 50 stocks
        if (i + 1) % 50 == 0:
            print(f"  Progress: {i + 1}/{total} | Failed so far: {len(failed)}")

        # Save checkpoint every 100 stocks
        if (i + 1) % 100 == 0:
            checkpoint_df = pd.DataFrame(enriched)
            checkpoint_df.to_csv(output_csv, index=False)
            print(f"  Checkpoint saved to {output_csv}\n")

        time.sleep(0.5)

    # Final save
    final_df = pd.DataFrame(enriched)
    final_df.to_csv(output_csv, index=False)

    print(f"\n--- Done ---")
    print(f"Total enriched : {len(final_df)}")
    print(f"Failed symbols : {len(failed)}")
    if failed:
        print(f"Failed list    : {failed}")
    print(f"Saved to       : {output_csv}")

    return final_df

if __name__ == "__main__":
    init_session()

    # Step 1 — fetch Bhav Copy
    eq_df = fetch_bhav_copy("20250328")

    if eq_df is not None:
        # Step 2 — extract stock master
        stock_master = extract_stock_master(eq_df)

        # Step 3 — enrich all stocks
        # This takes ~20-30 mins for full run
        # Change to sample_size=50 for a quick test first
        FULL_RUN = True   # set to True when ready for full run

        if not FULL_RUN:
            print("TEST MODE — enriching 50 stocks only")
            print("Set FULL_RUN = True for complete ingestion\n")
            stock_master = stock_master.head(50)

        final_df = enrich_stock_master(stock_master)

        print("\nSample output:")
        print(final_df[['isin', 'symbol', 'company_name',
                        'industry', 'listing_date',
                        'is_fno', 'is_active']].head(10).to_string())