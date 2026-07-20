# NSE Market Intelligence — MCP Server

A [Model Context Protocol](https://modelcontextprotocol.io) server that gives Claude (Desktop or Code) direct, read-only access to a PostgreSQL database of Indian stock market data — daily OHLCV prices, quarterly/annual fundamentals, shareholding patterns, corporate actions, and peer comparisons. Built on [FastMCP](https://github.com/jlowin/fastmcp).

Point Claude at your own market database and ask it things like *"which IT stocks are trading near their 52-week low with ROE above 20%?"* — Claude picks the right tool, runs the query, and reasons over the result.

## Why an MCP server instead of a chatbot UI

Claude already knows how to explore data conversationally — it doesn't need a bespoke frontend. Exposing typed tools over MCP means the analysis surface (screening, trend detection, peer comparison) grows by adding a Python function, not by building new UI. The `query_nse` escape hatch also lets Claude fall back to raw SQL for anything the typed tools don't cover.

## Tools

| Module | Tools |
|---|---|
| `tools/prices.py` | `get_price_history`, `get_weekly_ohlcv`, `get_volume_spikes`, `get_price_performance` |
| `tools/fundamentals.py` | `get_quarterly_results`, `get_annual_results`, `get_stock_overview`, `get_revenue_growth_trend`, `get_shareholding_pattern`, `get_corporate_actions`, `get_peer_comparison`, `compare_quarterly_results` |
| `tools/screener.py` | `screen_stocks`, `find_near_52w_low`, `find_consistent_profit_growers`, `get_sector_overview`, `find_improving_current_ratio` |
| `server.py` | `query_nse(sql)` — raw SQL escape hatch (SELECT/WITH only) |

Every tool ultimately calls `execute_readonly_sql()` in `db.py`, which:
- Rejects any statement that isn't `SELECT`/`WITH`, and blocks write keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `GRANT`, `REVOKE`) via word-boundary matching
- Enforces a 15s statement timeout and a 500-row result cap
- Returns results as a markdown table (readable by both humans and the model)

## Setup

```bash
cd nse-mcp
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in DATABASE_URL
```

`.env`:
```env
DATABASE_URL=postgresql://user:password@localhost:5432/nse_market_data
```

Run it standalone to sanity-check the connection:
```bash
python server.py
```

### Connect it to Claude Desktop

Add to `claude_desktop_config.json` (Settings → Developer → Edit Config):

```json
{
  "mcpServers": {
    "nse-market-intelligence": {
      "command": "/absolute/path/to/nse-mcp/.venv/bin/python",
      "args": ["/absolute/path/to/nse-mcp/server.py"]
    }
  }
}
```

Restart Claude Desktop. The tools above become available in any conversation.

### Connect it to Claude Code

```bash
claude mcp add nse-market-intelligence /absolute/path/to/nse-mcp/.venv/bin/python /absolute/path/to/nse-mcp/server.py
```

## Example prompts

- "Show me TCS's price performance over the last 6 months vs INFY and WIPRO."
- "Find IT sector stocks with ROE above 20% and P/E under 30."
- "Which stocks have grown net profit YoY for 6 consecutive quarters?"
- "Get RELIANCE's shareholding pattern for the last 4 periods — is promoter holding rising or falling?"
- "Any unusual volume spikes in HDFC over the last 3 months?"
- "Compare quarterly results for TCS, INFY, and WIPRO side by side."

## Schema reference

The database is populated by the ingestion pipeline in [`../stock-data-service`](../stock-data-service). Key tables:

| Table | Contents |
|---|---|
| `stocks` | Symbol, company name, sector, live overview (P/E, market cap, 52w high/low, ROE, ROCE, …) |
| `daily_prices` | OHLCV, keyed by `(stock_id, date)` |
| `quarterly_results` | Quarterly/annual P&L, balance sheet, cash flow, ratios |
| `corporate_actions` | Dividends, splits, bonuses, rights |
| `shareholding_patterns` | Promoter / FII / DII / public holding by period |
| `stock_peers` | Screener.in peer comparison snapshots |

## Known limitations

- The typed tool functions build SQL via f-string interpolation rather than parameterized queries. This is safe from destructive injection because `execute_readonly_sql()` blocks any write keyword regardless of how the query was assembled, but it isn't hardened the way a multi-tenant service would need to be. Fine for a single-user local server pointed at your own database; don't expose this server to untrusted input without adding parameterized queries first.
- No test suite yet — tools are validated manually against a local database.
