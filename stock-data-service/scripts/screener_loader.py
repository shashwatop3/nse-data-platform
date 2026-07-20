"""
screener_loader.py
Scrapes screener.in HTML pages and upserts data into:
  - stocks              (overview: market_cap, pe, 52w high/low, etc.)
  - quarterly_results   (income statement, balance sheet, cash flows, ratios)
  - corporate_actions   (dividends, splits, bonuses)
  - shareholding_patterns
  - stock_peers

Credentials and DB config are read from stock-data-service/.env automatically.

Requirements:
    pip install requests psycopg2-binary beautifulsoup4 lxml

Usage:
    python screener_loader.py --symbol RELIANCE          # single stock
    python screener_loader.py --all                      # all active stocks
    python screener_loader.py --all --limit 20           # test run
    python screener_loader.py --all --resume             # skip already-loaded stocks
"""

import argparse
import os
import re
import time
import calendar
import json
from datetime import date, datetime

import psycopg2
from psycopg2.extras import execute_batch, Json
import requests
from bs4 import BeautifulSoup


# ── Config from .env ──────────────────────────────────────────────────────────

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

BASE_URL = "https://www.screener.in"
HEADERS  = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept"    : "text/html,application/xhtml+xml,*/*",
    "Accept-Language": "en-US,en;q=0.9",
}


# ── Auth ──────────────────────────────────────────────────────────────────────

def login(email, password):
    s = requests.Session()
    s.headers.update(HEADERS)
    r = s.get(f"{BASE_URL}/login/", timeout=10)
    csrf_match = re.search(r'name="csrfmiddlewaretoken"[^>]*value="([^"]+)"', r.text)
    if not csrf_match:
        raise RuntimeError("Could not find CSRF token on login page")
    resp = s.post(f"{BASE_URL}/login/", data={
        "csrfmiddlewaretoken": csrf_match.group(1),
        "username": email,
        "password": password,
    }, headers={"Referer": f"{BASE_URL}/login/"}, timeout=10)
    if "/login/" in resp.url:
        raise RuntimeError("Screener login failed — check SCREENER_EMAIL and SCREENER_PASSWORD in .env")
    print(f"Logged in to screener.in as {email}", flush=True)
    time.sleep(1)
    return s


# ── HTTP ──────────────────────────────────────────────────────────────────────

def get_page(session, url, max_retries=5, base_delay=3.0):
    """GET with exponential backoff on 429/403. Returns BeautifulSoup or None on 404."""
    for attempt in range(max_retries):
        try:
            resp = session.get(url, timeout=20)
            if resp.status_code == 404:
                return None
            if resp.status_code in (429, 403):
                wait = base_delay * (2 ** attempt)
                print(f"  [{resp.status_code}] Rate limited — waiting {wait:.0f}s", flush=True)
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return BeautifulSoup(resp.text, "lxml")
        except requests.exceptions.Timeout:
            time.sleep(base_delay * (2 ** attempt))
        except requests.exceptions.ConnectionError:
            time.sleep(base_delay * (2 ** attempt))
    raise RuntimeError(f"Failed after {max_retries} attempts: {url}")


def fetch_company(session, symbol):
    """
    Fetch company page. Tries consolidated first, then standalone.
    Returns (soup, report_type, slug) or (None, None, None).
    """
    # First use search to get the correct slug (handles aliases like ABB→ABBOTINDIA)
    slug = resolve_slug(session, symbol)
    if not slug:
        return None, None, None

    for consolidated in (True, False):
        suffix = "consolidated/" if consolidated else ""
        url  = f"{BASE_URL}/company/{slug}/{suffix}"
        soup = get_page(session, url)
        if soup:
            report_type = "Consolidated" if consolidated else "Standalone"
            return soup, report_type, slug

    return None, None, None


def resolve_slug(session, symbol):
    """
    Search screener for the symbol and return its URL slug.
    Search API needs no auth. Returns slug string or None.
    """
    try:
        resp = session.get(f"{BASE_URL}/api/company/search/?q={symbol}", timeout=10)
        if resp.status_code != 200:
            return None
        results = resp.json()
        if not results:
            return None

        # Extract slug from "/company/SLUG/" or "/company/SLUG/consolidated/"
        def slug_from(url):
            parts = (url or "").strip("/").split("/")
            return parts[1] if len(parts) >= 2 else None

        # Prefer result whose slug exactly matches our symbol
        for r in results:
            s = slug_from(r.get("url"))
            if s and s.upper() == symbol.upper():
                return s

        # Fall back to first result
        return slug_from(results[0].get("url"))
    except Exception:
        return None


# ── HTML Parsers ──────────────────────────────────────────────────────────────

def parse_num(text):
    """Strip formatting and return float, or None."""
    if not text:
        return None
    s = re.sub(r"[₹,%\s]", "", str(text)).strip()
    if not s or s in ("-", "--", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_int(text):
    f = parse_num(text)
    return int(f) if f is not None else None


def parse_period_date(label):
    """'Mar 2023' → date(2023,3,31), 'Sep 2024' → date(2024,9,30)"""
    months = {"Jan":1,"Feb":2,"Mar":3,"Apr":4,"May":5,"Jun":6,
              "Jul":7,"Aug":8,"Sep":9,"Oct":10,"Nov":11,"Dec":12}
    parts = label.strip().split()
    if len(parts) != 2:
        return None
    m = months.get(parts[0])
    if not m:
        return None
    try:
        y    = int(parts[1])
        last = calendar.monthrange(y, m)[1]
        return date(y, m, last)
    except ValueError:
        return None


def parse_table(soup, section_id):
    """
    Parse a screener data-table inside a section.
    Returns (periods: list[str], rows: dict[label → list[str]])
    """
    section = soup.find(id=section_id)
    if not section:
        return [], {}

    table = section.find("table", class_="data-table")
    if not table:
        return [], {}

    # Headers — grab text of each <th> except first empty one
    thead = table.find("thead")
    if not thead:
        return [], {}
    headers = [th.get_text(strip=True) for th in thead.find_all("th")][1:]

    # Rows
    row_data = {}
    tbody = table.find("tbody")
    if not tbody:
        return headers, {}
    for tr in tbody.find_all("tr"):
        tds = tr.find_all("td")
        if not tds:
            continue
        label  = tds[0].get_text(strip=True).rstrip("+")  # screener appends + to expandable rows
        values = [td.get_text(strip=True) for td in tds[1:]]
        row_data[label] = values

    return headers, row_data


def get_val(row_data, key, idx):
    vals = row_data.get(key, [])
    return vals[idx] if idx < len(vals) else None


# ── Scrapers ──────────────────────────────────────────────────────────────────

def scrape_overview(soup, isin):
    """Extract top ratios (market cap, PE, 52w H/L, etc.) and about text."""
    ratios = {}
    ul = soup.find("ul", id="top-ratios")
    if ul:
        for li in ul.find_all("li"):
            name_el  = li.find("span", class_="name")
            value_els = li.find_all("span", class_="number")
            if not name_el or not value_els:
                continue
            name = name_el.get_text(strip=True).lower()
            # High/Low is two numbers — store separately
            if "high / low" in name or "52 week" in name:
                nums = [v.get_text(strip=True) for v in value_els]
                ratios["52w_high"] = nums[0] if nums else None
                ratios["52w_low"]  = nums[1] if len(nums) > 1 else None
            else:
                ratios[name] = value_els[0].get_text(strip=True)

    about_el = soup.find("div", class_="company-description") or soup.find("p", class_="about")
    about    = about_el.get_text(separator=" ", strip=True) if about_el else None

    # BSE / NSE codes from the page header
    bse_code = nse_code = None
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "bseindia.com" in href:
            bse_code = a.get_text(strip=True)
        if "nseindia.com" in href:
            nse_code = a.get_text(strip=True)

    return {
        "market_cap"   : parse_num(ratios.get("market cap")),
        "current_price": parse_num(ratios.get("current price")),
        "high_52w"     : parse_num(ratios.get("52w_high")),
        "low_52w"      : parse_num(ratios.get("52w_low")),
        "stock_pe"     : parse_num(ratios.get("stock p/e")),
        "book_value"   : parse_num(ratios.get("book value")),
        "dividend_yield": parse_num(ratios.get("dividend yield")),
        "roce"         : parse_num(ratios.get("roce")),
        "roe"          : parse_num(ratios.get("roe")),
        "face_value"   : parse_num(ratios.get("face value")),
        "about"        : about,
        "bse_code"     : bse_code,
        "nse_code"     : nse_code,
    }


def scrape_quarters(soup, isin, report_type):
    """Quarterly income statement."""
    periods, rows = parse_table(soup, "quarters")
    results = []
    for i, period_label in enumerate(periods):
        d = parse_period_date(period_label)
        if not d:
            continue
        results.append({
            "isin": isin, "period_end_date": d,
            "period_type": "Q", "report_type": report_type,
            "sales"           : parse_int(get_val(rows, "Sales", i)),
            "expenses"        : parse_int(get_val(rows, "Expenses", i)),
            "operating_profit": parse_int(get_val(rows, "Operating Profit", i)),
            "opm"             : parse_num(get_val(rows, "OPM %", i)),
            "other_income"    : parse_int(get_val(rows, "Other Income", i)),
            "interest"        : parse_int(get_val(rows, "Interest", i)),
            "depreciation"    : parse_int(get_val(rows, "Depreciation", i)),
            "pbt"             : parse_int(get_val(rows, "Profit before tax", i)),
            "tax_percent"     : parse_num(get_val(rows, "Tax %", i)),
            "net_profit"      : parse_int(get_val(rows, "Net Profit", i)),
            "eps"             : parse_num(get_val(rows, "EPS in Rs", i)),
        })
    return results


def scrape_profit_loss(soup, isin, report_type):
    """Annual profit & loss (same rows as quarters but annual)."""
    periods, rows = parse_table(soup, "profit-loss")
    results = []
    for i, period_label in enumerate(periods):
        d = parse_period_date(period_label)
        if not d:
            continue
        results.append({
            "isin": isin, "period_end_date": d,
            "period_type": "Annual", "report_type": report_type,
            "sales"           : parse_int(get_val(rows, "Sales", i)),
            "expenses"        : parse_int(get_val(rows, "Expenses", i)),
            "operating_profit": parse_int(get_val(rows, "Operating Profit", i)),
            "opm"             : parse_num(get_val(rows, "OPM %", i)),
            "other_income"    : parse_int(get_val(rows, "Other Income", i)),
            "interest"        : parse_int(get_val(rows, "Interest", i)),
            "depreciation"    : parse_int(get_val(rows, "Depreciation", i)),
            "pbt"             : parse_int(get_val(rows, "Profit before tax", i)),
            "tax_percent"     : parse_num(get_val(rows, "Tax %", i)),
            "net_profit"      : parse_int(get_val(rows, "Net Profit", i)),
            "eps"             : parse_num(get_val(rows, "EPS in Rs", i)),
            "dividend_payout" : parse_num(get_val(rows, "Dividend Payout %", i)),
        })
    return results


def scrape_balance_sheet(soup, isin, report_type):
    periods, rows = parse_table(soup, "balance-sheet")
    results = []
    for i, period_label in enumerate(periods):
        d = parse_period_date(period_label)
        if not d:
            continue
        results.append({
            "isin": isin, "period_end_date": d,
            "period_type": "Annual", "report_type": report_type,
            "equity_capital"   : parse_int(get_val(rows, "Equity Capital", i)),
            "reserves"         : parse_int(get_val(rows, "Reserves", i)),
            "borrowings"       : parse_int(get_val(rows, "Borrowings", i)),
            "other_liabilities": parse_int(get_val(rows, "Other Liabilities", i)),
            "total_liabilities": parse_int(get_val(rows, "Total Liabilities", i)),
            "fixed_assets"     : parse_int(get_val(rows, "Fixed Assets", i)),
            "cwip"             : parse_int(get_val(rows, "CWIP", i)),
            "investments"      : parse_int(get_val(rows, "Investments", i)),
            "other_assets"     : parse_int(get_val(rows, "Other Assets", i)),
            "total_assets"     : parse_int(get_val(rows, "Total Assets", i)),
        })
    return results


def scrape_cash_flows(soup, isin, report_type):
    periods, rows = parse_table(soup, "cash-flow")
    results = []
    for i, period_label in enumerate(periods):
        d = parse_period_date(period_label)
        if not d:
            continue
        results.append({
            "isin": isin, "period_end_date": d,
            "period_type": "Annual", "report_type": report_type,
            "cfo"          : parse_int(get_val(rows, "Cash from Operating Activity", i)),
            "cfi"          : parse_int(get_val(rows, "Cash from Investing Activity", i)),
            "cff"          : parse_int(get_val(rows, "Cash from Financing Activity", i)),
            "net_cash_flow": parse_int(get_val(rows, "Net Cash Flow", i)),
        })
    return results


def scrape_ratios(soup, isin, report_type):
    periods, rows = parse_table(soup, "ratios")
    results = []
    for i, period_label in enumerate(periods):
        d = parse_period_date(period_label)
        if not d:
            continue
        results.append({
            "isin": isin, "period_end_date": d,
            "period_type": "Annual", "report_type": report_type,
            "debtor_days"          : parse_num(get_val(rows, "Debtor Days", i)),
            "inventory_days"       : parse_num(get_val(rows, "Inventory Days", i)),
            "days_payable"         : parse_num(get_val(rows, "Days Payable", i)),
            "cash_conversion_cycle": parse_num(get_val(rows, "Cash Conversion Cycle", i)),
            "working_capital_days" : parse_num(get_val(rows, "Working Capital Days", i)),
            "roce"                 : parse_num(get_val(rows, "ROCE %", i)),
        })
    return results


def scrape_shareholding(soup, isin):
    """Parse quarterly shareholding pattern table."""
    section = soup.find(id="shareholding")
    if not section:
        return []

    # Use the quarterly tab table
    qtab = section.find(id="quarterly-shp")
    if not qtab:
        qtab = section  # fallback to whole section

    table = qtab.find("table", class_="data-table")
    if not table:
        return []

    thead = table.find("thead")
    periods = [th.get_text(strip=True) for th in thead.find_all("th")][1:] if thead else []

    rows = {}
    tbody = table.find("tbody")
    if tbody:
        for tr in tbody.find_all("tr"):
            tds = tr.find_all("td")
            if not tds:
                continue
            label  = tds[0].get_text(strip=True).rstrip("+")
            values = [td.get_text(strip=True).replace("%", "").strip() for td in tds[1:]]
            rows[label] = values

    results = []
    for i, period in enumerate(periods):
        results.append({
            "isin"          : isin,
            "period"        : period,
            "promoters"     : parse_num(get_val(rows, "Promoters", i)),
            "fii"           : parse_num(get_val(rows, "FIIs", i)),
            "dii"           : parse_num(get_val(rows, "DIIs", i)),
            "public_holding": parse_num(get_val(rows, "Public", i)),
            "others"        : parse_num(get_val(rows, "Others", i)),
        })
    return results


def _parse_peers_table(table, isin):
    """Parse a screener peers data-table and return list of peer dicts."""
    # Sector pages put <th> rows directly inside <tbody> (no <thead>)
    thead = table.find("thead")
    if thead:
        col_headers = [th.get_text(strip=True) for th in thead.find_all("th")]
        header_tr = None
    else:
        # Find first <tr> containing <th> elements
        tbody = table.find("tbody")
        header_tr = tbody.find("tr") if tbody else None
        if header_tr is None:
            return []
        col_headers = [th.get_text(strip=True) for th in header_tr.find_all("th")]

    def col_idx(name):
        for i, h in enumerate(col_headers):
            if name.lower() in h.lower():
                return i
        return None

    peers = []
    tbody = table.find("tbody")
    if not tbody:
        return []
    for tr in tbody.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 3:
            continue

        def cell(name):
            idx = col_idx(name)
            return tds[idx].get_text(strip=True) if idx is not None and idx < len(tds) else None

        name_td = tds[col_idx("Name")] if col_idx("Name") is not None else None
        peer_name   = name_td.get_text(strip=True) if name_td else None
        peer_symbol = None
        if name_td:
            a = name_td.find("a", href=True)
            if a:
                # href="/company/RELIANCE/consolidated/" or "/company/RELIANCE/"
                parts = a["href"].strip("/").split("/")
                peer_symbol = parts[1] if len(parts) >= 2 else None

        if not peer_name:
            continue

        peers.append({
            "isin"          : isin,
            "peer_name"     : peer_name,
            "peer_symbol"   : peer_symbol,
            "cmp"           : parse_num(cell("CMP")),
            "pe"            : parse_num(cell("P/E")),
            "market_cap"    : parse_num(cell("Mar Cap")),
            "div_yield"     : parse_num(cell("Div Yld")),
            "np_qtr"        : parse_num(cell("NP Qtr")),
            "qtr_profit_var": parse_num(cell("Qtr Profit Var")),
            "sales_qtr"     : parse_num(cell("Sales Qtr")),
            "qtr_sales_var" : parse_num(cell("Qtr Sales Var")),
            "roce"          : parse_num(cell("ROCE")),
        })
    return peers


def scrape_peers(session, soup, isin):
    """
    Fetch peers from the industry/sector page linked in the #peers section.
    Screener lazy-loads the peers table via AJAX from the industry page —
    it is NOT embedded in the company page HTML.
    """
    section = soup.find(id="peers")
    if not section:
        return []

    # Find the industry/sector URL from the sub-links in #peers
    # e.g. <a href="/market/IN03/IN0301/IN030103/IN030103001/">Cement</a>
    sector_url = None
    for a in section.find_all("a", href=True):
        href = a["href"]
        if href.startswith("/market/"):
            sector_url = f"{BASE_URL}{href}"
            break

    if not sector_url:
        return []

    sector_soup = get_page(session, sector_url)
    if not sector_soup:
        return []

    table = sector_soup.find("table", class_="data-table")
    if not table:
        return []

    return _parse_peers_table(table, isin)


def scrape_corporate_actions(soup, isin):
    """Parse corporate actions (dividends, splits, etc.) from the documents section."""
    ACTION_MAP = {
        "dividend": "DIVIDEND", "div": "DIVIDEND", "interim": "DIVIDEND",
        "final": "DIVIDEND", "split": "SPLIT", "sub-division": "SPLIT",
        "bonus": "BONUS", "rights": "RIGHTS",
    }

    def classify(text):
        t = text.lower()
        for k, v in ACTION_MAP.items():
            if k in t:
                return v
        return "OTHER"

    results = []
    # Screener lists corporate actions in a table under #documents or inline
    for table in soup.find_all("table", class_="data-table"):
        headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
        if not any("ex-date" in h or "ex date" in h for h in headers):
            continue

        date_col   = next((i for i, h in enumerate(headers) if "ex-date" in h or "ex date" in h), None)
        action_col = next((i for i, h in enumerate(headers) if "purpose" in h or "action" in h or "detail" in h), None)
        if date_col is None:
            continue

        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if not tds or len(tds) <= date_col:
                continue
            date_str   = tds[date_col].get_text(strip=True)
            action_txt = tds[action_col].get_text(strip=True) if action_col and action_col < len(tds) else ""
            try:
                # Dates may be "08-Apr-2026" or "2026-04-08"
                try:
                    ex_date = date.fromisoformat(date_str)
                except ValueError:
                    ex_date = datetime.strptime(date_str, "%d-%b-%Y").date()
                results.append({
                    "isin"       : isin,
                    "action_type": classify(action_txt),
                    "ex_date"    : ex_date,
                    "details"    : json.dumps({"description": action_txt}),
                })
            except Exception:
                continue
    return results


# ── DB upserts ────────────────────────────────────────────────────────────────

def upsert_overview(conn, isin, slug, data):
    sql = """
        UPDATE stocks SET
            screener_slug  = %s,
            market_cap     = %s, current_price = %s,
            high_52w       = %s, low_52w       = %s,
            stock_pe       = %s, book_value    = %s,
            dividend_yield = %s, roce          = %s,
            roe            = %s, face_value    = %s,
            about          = %s, bse_code      = %s,
            updated_at     = NOW()
        WHERE isin = %s
    """
    with conn.cursor() as cur:
        cur.execute(sql, (
            slug,
            data["market_cap"], data["current_price"],
            data["high_52w"],   data["low_52w"],
            data["stock_pe"],   data["book_value"],
            data["dividend_yield"], data["roce"],
            data["roe"],        data["face_value"],
            data["about"],      data["bse_code"],
            isin,
        ))


QUARTERLY_UPSERT = """
INSERT INTO quarterly_results (
    stock_id, period_end_date, period_type, report_type,
    sales, expenses, operating_profit, opm, other_income,
    interest, depreciation, pbt, tax_percent, net_profit, eps,
    equity_capital, reserves, borrowings, other_liabilities, total_liabilities,
    fixed_assets, cwip, investments, other_assets, total_assets,
    cfo, cfi, cff, net_cash_flow,
    debtor_days, inventory_days, days_payable,
    cash_conversion_cycle, working_capital_days, roce
) VALUES (
    %(stock_id)s, %(period_end_date)s, %(period_type)s, %(report_type)s,
    %(sales)s, %(expenses)s, %(operating_profit)s, %(opm)s, %(other_income)s,
    %(interest)s, %(depreciation)s, %(pbt)s, %(tax_percent)s, %(net_profit)s, %(eps)s,
    %(equity_capital)s, %(reserves)s, %(borrowings)s, %(other_liabilities)s, %(total_liabilities)s,
    %(fixed_assets)s, %(cwip)s, %(investments)s, %(other_assets)s, %(total_assets)s,
    %(cfo)s, %(cfi)s, %(cff)s, %(net_cash_flow)s,
    %(debtor_days)s, %(inventory_days)s, %(days_payable)s,
    %(cash_conversion_cycle)s, %(working_capital_days)s, %(roce)s
)
ON CONFLICT (stock_id, period_end_date, period_type, report_type) DO UPDATE SET
    sales               = COALESCE(EXCLUDED.sales,               quarterly_results.sales),
    expenses            = COALESCE(EXCLUDED.expenses,            quarterly_results.expenses),
    operating_profit    = COALESCE(EXCLUDED.operating_profit,    quarterly_results.operating_profit),
    opm                 = COALESCE(EXCLUDED.opm,                 quarterly_results.opm),
    other_income        = COALESCE(EXCLUDED.other_income,        quarterly_results.other_income),
    interest            = COALESCE(EXCLUDED.interest,            quarterly_results.interest),
    depreciation        = COALESCE(EXCLUDED.depreciation,        quarterly_results.depreciation),
    pbt                 = COALESCE(EXCLUDED.pbt,                 quarterly_results.pbt),
    tax_percent         = COALESCE(EXCLUDED.tax_percent,         quarterly_results.tax_percent),
    net_profit          = COALESCE(EXCLUDED.net_profit,          quarterly_results.net_profit),
    eps                 = COALESCE(EXCLUDED.eps,                 quarterly_results.eps),
    equity_capital      = COALESCE(EXCLUDED.equity_capital,      quarterly_results.equity_capital),
    reserves            = COALESCE(EXCLUDED.reserves,            quarterly_results.reserves),
    borrowings          = COALESCE(EXCLUDED.borrowings,          quarterly_results.borrowings),
    other_liabilities   = COALESCE(EXCLUDED.other_liabilities,   quarterly_results.other_liabilities),
    total_liabilities   = COALESCE(EXCLUDED.total_liabilities,   quarterly_results.total_liabilities),
    fixed_assets        = COALESCE(EXCLUDED.fixed_assets,        quarterly_results.fixed_assets),
    cwip                = COALESCE(EXCLUDED.cwip,                quarterly_results.cwip),
    investments         = COALESCE(EXCLUDED.investments,         quarterly_results.investments),
    other_assets        = COALESCE(EXCLUDED.other_assets,        quarterly_results.other_assets),
    total_assets        = COALESCE(EXCLUDED.total_assets,        quarterly_results.total_assets),
    cfo                 = COALESCE(EXCLUDED.cfo,                 quarterly_results.cfo),
    cfi                 = COALESCE(EXCLUDED.cfi,                 quarterly_results.cfi),
    cff                 = COALESCE(EXCLUDED.cff,                 quarterly_results.cff),
    net_cash_flow       = COALESCE(EXCLUDED.net_cash_flow,       quarterly_results.net_cash_flow),
    debtor_days         = COALESCE(EXCLUDED.debtor_days,         quarterly_results.debtor_days),
    inventory_days      = COALESCE(EXCLUDED.inventory_days,      quarterly_results.inventory_days),
    days_payable        = COALESCE(EXCLUDED.days_payable,        quarterly_results.days_payable),
    cash_conversion_cycle = COALESCE(EXCLUDED.cash_conversion_cycle, quarterly_results.cash_conversion_cycle),
    working_capital_days  = COALESCE(EXCLUDED.working_capital_days,  quarterly_results.working_capital_days),
    roce                = COALESCE(EXCLUDED.roce,                quarterly_results.roce)
"""


def _fill_nulls(row):
    """Ensure all QUARTERLY_UPSERT keys exist in the row dict."""
    defaults = {
        "sales": None, "expenses": None, "operating_profit": None, "opm": None,
        "other_income": None, "interest": None, "depreciation": None, "pbt": None,
        "tax_percent": None, "net_profit": None, "eps": None,
        "equity_capital": None, "reserves": None, "borrowings": None,
        "other_liabilities": None, "total_liabilities": None, "fixed_assets": None,
        "cwip": None, "investments": None, "other_assets": None, "total_assets": None,
        "cfo": None, "cfi": None, "cff": None, "net_cash_flow": None,
        "debtor_days": None, "inventory_days": None, "days_payable": None,
        "cash_conversion_cycle": None, "working_capital_days": None, "roce": None,
        "dividend_payout": None,
    }
    return {**defaults, **row}


def upsert_quarterly(conn, rows):
    if not rows:
        return
    with conn.cursor() as cur:
        execute_batch(cur, QUARTERLY_UPSERT, [_fill_nulls(r) for r in rows])


def upsert_shareholding(conn, stock_id, rows):
    if not rows:
        return
    for row in rows:
        row["stock_id"] = stock_id
    sql = """
        INSERT INTO shareholding_patterns (stock_id, period, promoters, fii, dii, public_holding, others)
        VALUES (%(stock_id)s, %(period)s, %(promoters)s, %(fii)s, %(dii)s, %(public_holding)s, %(others)s)
        ON CONFLICT (stock_id, period) DO UPDATE SET
            promoters     = EXCLUDED.promoters,
            fii           = EXCLUDED.fii,
            dii           = EXCLUDED.dii,
            public_holding= EXCLUDED.public_holding,
            others        = EXCLUDED.others
    """
    with conn.cursor() as cur:
        execute_batch(cur, sql, rows)


def upsert_peers(conn, stock_id, rows):
    if not rows:
        return
    for row in rows:
        row["stock_id"] = stock_id
    with conn.cursor() as cur:
        cur.execute("DELETE FROM stock_peers WHERE stock_id = %s", (stock_id,))
    sql = """
        INSERT INTO stock_peers
            (stock_id, peer_name, peer_symbol, cmp, pe, market_cap,
             div_yield, np_qtr, qtr_profit_var, sales_qtr, qtr_sales_var, roce, updated_at)
        VALUES
            (%(stock_id)s, %(peer_name)s, %(peer_symbol)s, %(cmp)s, %(pe)s, %(market_cap)s,
             %(div_yield)s, %(np_qtr)s, %(qtr_profit_var)s, %(sales_qtr)s, %(qtr_sales_var)s,
             %(roce)s, NOW())
    """
    with conn.cursor() as cur:
        execute_batch(cur, sql, rows)


def upsert_corporate_actions(conn, stock_id, rows):
    if not rows:
        return
    for row in rows:
        row["stock_id"] = stock_id
    sql = """
        INSERT INTO corporate_actions (stock_id, action_type, ex_date, details, created_at)
        VALUES (%(stock_id)s, %(action_type)s, %(ex_date)s, %(details)s, NOW())
        ON CONFLICT (stock_id, action_type, ex_date) DO UPDATE SET
            details = EXCLUDED.details
    """
    with conn.cursor() as cur:
        execute_batch(cur, sql, rows)


# ── Core per-stock loader ─────────────────────────────────────────────────────

def load_stock(session, conn, stock_id, isin, symbol):
    soup, report_type, slug = fetch_company(session, symbol)
    if not soup:
        return {"status": "NOT_FOUND"}

    overview = scrape_overview(soup, isin)
    upsert_overview(conn, isin, slug, overview)

    q_rows  = scrape_quarters(soup, isin, report_type)
    pl_rows = scrape_profit_loss(soup, isin, report_type)
    bs_rows = scrape_balance_sheet(soup, isin, report_type)
    cf_rows = scrape_cash_flows(soup, isin, report_type)
    rt_rows = scrape_ratios(soup, isin, report_type)

    quarterly_rows = q_rows + pl_rows + bs_rows + cf_rows + rt_rows
    for row in quarterly_rows:
        row["stock_id"] = stock_id
    upsert_quarterly(conn, quarterly_rows)

    sh_rows = scrape_shareholding(soup, isin)
    upsert_shareholding(conn, stock_id, sh_rows)

    peer_rows = scrape_peers(session, soup, isin)
    upsert_peers(conn, stock_id, peer_rows)

    conn.commit()

    return {
        "status"      : "OK",
        "report_type" : report_type,
        "quarters"    : len(q_rows),
        "profit_loss" : len(pl_rows),
        "balance_sheet": len(bs_rows),
        "cash_flows"  : len(cf_rows),
        "ratios"      : len(rt_rows),
        "shareholding": len(sh_rows),
        "peers"       : len(peer_rows),
    }


# ── DB helpers ────────────────────────────────────────────────────────────────

def get_active_stocks(conn, symbol_filter=None, limit=None):
    with conn.cursor() as cur:
        if symbol_filter:
            cur.execute("SELECT id, isin, symbol FROM stocks WHERE symbol = %s", (symbol_filter.upper(),))
        else:
            q = "SELECT id, isin, symbol FROM stocks WHERE is_active = true ORDER BY symbol"
            if limit:
                q += f" LIMIT {limit}"
            cur.execute(q)
        return cur.fetchall()


def get_already_loaded(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT isin FROM stocks WHERE market_cap IS NOT NULL")
        return {row[0] for row in cur.fetchall()}


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email",    help="screener.in email (default: SCREENER_EMAIL from .env)")
    parser.add_argument("--password", help="screener.in password (default: SCREENER_PASSWORD from .env)")
    parser.add_argument("--symbol",   help="Single stock symbol")
    parser.add_argument("--all",      action="store_true", help="Process all active stocks")
    parser.add_argument("--limit",    type=int, help="Max stocks (for testing)")
    parser.add_argument("--delay",    type=float, default=2.0, help="Seconds between requests (default 2.0)")
    parser.add_argument("--resume",   action="store_true", help="Skip stocks already loaded (market_cap not null)")
    args = parser.parse_args()

    if not args.symbol and not args.all:
        parser.error("Provide --symbol SYMBOL or --all")

    email    = args.email    or _ENV.get("SCREENER_EMAIL", "")
    password = args.password or _ENV.get("SCREENER_PASSWORD", "")
    if not email or not password:
        parser.error("Set SCREENER_EMAIL and SCREENER_PASSWORD in .env (or pass --email / --password)")

    conn    = psycopg2.connect(**DB_CONFIG)
    session = login(email, password)

    stocks = get_active_stocks(conn, symbol_filter=args.symbol, limit=args.limit)

    if args.resume and not args.symbol:
        already = get_already_loaded(conn)
        before  = len(stocks)
        stocks  = [(stock_id, isin, sym) for stock_id, isin, sym in stocks if isin not in already]
        print(f"Resume mode: skipping {before - len(stocks)} already-loaded stocks.")

    total = len(stocks)
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] Processing {total} stock(s)...\n")

    ok = skipped = errors = 0

    for i, (stock_id, isin, symbol) in enumerate(stocks, 1):
        try:
            res = load_stock(session, conn, stock_id, isin, symbol)
            if res["status"] == "NOT_FOUND":
                skipped += 1
                print(f"[{i}/{total}] {symbol:<20} NOT FOUND", flush=True)
            else:
                ok += 1
                print(f"[{i}/{total}] {symbol:<20} OK  "
                      f"Q={res['quarters']}  PL={res['profit_loss']}  "
                      f"BS={res['balance_sheet']}  CF={res['cash_flows']}  "
                      f"Ratios={res['ratios']}  SH={res['shareholding']}  "
                      f"Peers={res['peers']}  [{res['report_type']}]", flush=True)
        except Exception as e:
            errors += 1
            try:
                conn.rollback()
            except Exception:
                conn = psycopg2.connect(**DB_CONFIG)
            print(f"[{i}/{total}] {symbol:<20} ERROR: {e}", flush=True)

        if i < total:
            time.sleep(args.delay)

    conn.close()
    print(f"\n{'─'*60}")
    print(f"Done at {datetime.now():%Y-%m-%d %H:%M:%S}")
    print(f"  OK={ok}  Skipped={skipped}  Errors={errors}  Total={total}")


if __name__ == "__main__":
    main()
