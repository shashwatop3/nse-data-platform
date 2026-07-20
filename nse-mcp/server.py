"""
NSE Market Intelligence MCP Server
Connects Claude Desktop to your local bloomberg_lite PostgreSQL database.
"""

from mcp.server.fastmcp import FastMCP
from db import execute_readonly_sql
import tools.prices as prices_module
import tools.fundamentals as fundamentals_module
import tools.screener as screener_module

mcp = FastMCP("NSE Market Intelligence")


# ── Raw SQL escape hatch ──────────────────────────────────────────────────────

@mcp.tool()
def query_nse(sql: str) -> str:
    """
    Execute a read-only SQL SELECT query directly against the NSE database.

    Available tables:
      - stocks: symbol, company_name, sector, industry, market_cap, current_price,
                high_52w, low_52w, stock_pe, book_value, dividend_yield,
                roe, roce, face_value, about, is_active, isin, bse_code, nse_code
      - daily_prices: stock_id (FK→stocks.id), date, open, high, low, close, volume
      - quarterly_results: stock_id, period_end_date, period_type ('quarterly'/'annual'),
                           report_type, sales, expenses, operating_profit, opm,
                           net_profit, eps, borrowings, equity_capital, roce,
                           debtor_days, cash_conversion_cycle, net_cash_flow
      - corporate_actions: stock_id, action_type, ex_date, record_date, details
      - shareholding_patterns: stock_id, period, promoters, fii, dii, public_holding, others
      - stock_peers: stock_id, peer_name, peer_symbol, cmp, pe, market_cap
      - ingestion_log: job_name, status, started_at, completed_at, records_processed, error_message

    Always use LIMIT to avoid large result sets.
    Only SELECT and WITH (CTEs) are allowed.
    """
    return execute_readonly_sql(sql)


# ── Register tools from modules ───────────────────────────────────────────────

prices_module.register(mcp)
fundamentals_module.register(mcp)
screener_module.register(mcp)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run()
