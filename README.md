# NSE Market Intelligence

A data platform for Indian stock markets (NSE/BSE): a Spring Boot service that ingests daily prices, fundamentals, and corporate actions into PostgreSQL, plus a [Model Context Protocol](https://modelcontextprotocol.io) server that lets Claude query that data directly.

Two independently useful pieces:

- **[`stock-data-service/`](stock-data-service)** — Spring Boot REST API + ingestion pipeline. Pulls NSE Bhav Copy (daily OHLCV) and Screener.in fundamentals into a normalized PostgreSQL/TimescaleDB schema.
- **[`nse-mcp/`](nse-mcp)** — FastMCP server exposing that data as tools Claude can call: price history, quarterly results, fundamental screening, peer comparison. See its [README](nse-mcp/README.md) for the tool catalog and example prompts.

## Docs

- [`docs/PROJECT_EXPLAINER.md`](docs/PROJECT_EXPLAINER.md) — how the pieces fit together, domain vocabulary, the two ingestion paths, schema history
- [`docs/SPRING_BOOT_EXPLAINER.md`](docs/SPRING_BOOT_EXPLAINER.md) — Spring Boot concepts, taught through this codebase's actual annotations
- [`docs/SPRING_BOOT_CHEATSHEET.md`](docs/SPRING_BOOT_CHEATSHEET.md) — quick-reference tables for annotations, properties, and patterns used here

## Architecture

```
NSE Bhav Copy (daily CSV)  ─┐
Screener.in (scraped)       ├──► ingestion jobs ──► PostgreSQL/TimescaleDB ──► REST API
                             ┘         │                     ↑
                                       │                     │
                              scheduled backfill      MCP server ← Claude Desktop / Code
                              (cron + Python)
```

`stock-data-service` exposes REST endpoints for on-demand ingestion and querying; a set of Python scripts (`stock-data-service/scripts/`) handle the scheduled daily refresh and historical backfill via cron, writing to the same database. See [`stock-data-service/implementation.md`](stock-data-service/implementation.md) for the original design rationale.

## Stack

| Layer | Tech |
|---|---|
| API + ingestion | Spring Boot 4.0.5 (Java 22), Spring Data JPA, WebClient, Jsoup |
| Database | PostgreSQL 16 + TimescaleDB |
| Scheduled jobs | Python (psycopg2, requests, BeautifulSoup), cron |
| MCP server | Python, FastMCP |

## Prerequisites

- Java 22
- Python 3.11+
- Docker + Docker Compose (or a local PostgreSQL 16 with TimescaleDB)

## Quick start

### 1. Database

```bash
cd stock-data-service
cp .env.example .env   # set DB_URL / DB_USER / DB_PASSWORD
docker-compose up -d postgres
```

### 2. Backend

```bash
cd stock-data-service
./mvnw spring-boot:run
# REST API on http://localhost:8081, Swagger UI at /swagger-ui.html
```

### 3. Ingest some data

```bash
# Backfill one day of NSE prices
curl -X POST "http://localhost:8081/api/prices/ingest?date=2026-07-18"

# Scrape Screener.in fundamentals for a stock
curl -X POST "http://localhost:8081/api/screener/ingest/TCS"

# Check ingestion status
curl "http://localhost:8081/api/prices/ingest/status"
```

For bulk historical backfill or the scheduled daily refresh, see the scripts in `stock-data-service/scripts/` (each has a docstring with usage).

### 4. MCP server

```bash
cd nse-mcp
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # set DATABASE_URL
python server.py
```

Then point Claude Desktop or Claude Code at it — see [`nse-mcp/README.md`](nse-mcp/README.md) for the exact config.

## Database schema

Flyway migrations live in `stock-data-service/src/main/resources/db/migration/`. Notable design point: child tables (`daily_prices`, `quarterly_results`, `corporate_actions`, `shareholding_patterns`, `stock_peers`) were migrated from `isin`-based foreign keys to integer `stock_id` foreign keys (`V3__surrogate_key_migration.sql`) for faster joins at scale — `stocks.isin` remains the external reconciliation key.

| Table | Key |
|---|---|
| `daily_prices` | `(stock_id, date)` |
| `quarterly_results` | `(stock_id, period_end_date, period_type, report_type)` |
| `corporate_actions` | `(stock_id, action_type, ex_date)` |
| `shareholding_patterns` | `(stock_id, period)` |

## Notes

- This started as the data layer for a larger personal investment dashboard project; the frontend lives in a separate private repo.
- Screener.in data is scraped for personal/educational use — respect their terms of service if you adapt this.
- Ingestion targets are the free, publicly available NSE Bhav Copy archive and Screener.in; no paid data feeds are used.

## License

MIT — see [LICENSE](LICENSE).
