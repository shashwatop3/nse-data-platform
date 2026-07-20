# Project Explainer

A refresher on what this project actually does and how the pieces fit together, written for future-you coming back after a break.

## What this is

Two things that share one PostgreSQL database:

1. **`stock-data-service`** — a Spring Boot app that pulls Indian stock market data (NSE daily prices, Screener.in fundamentals) into Postgres, and exposes it over a REST API.
2. **`nse-mcp`** — a small Python server that lets Claude query that same database through typed tools, using the Model Context Protocol.

Nothing here talks to the other directly — they're connected only through the shared database.

## Domain vocabulary (things that aren't obvious from the code)

| Term | Meaning |
|---|---|
| **Bhav Copy** | NSE's official end-of-day dump: one row per traded security (OHLCV) for one day. Published as a CSV inside a ZIP at a predictable URL. This is the primary price data source. |
| **ISIN** | International Securities Identification Number — a 12-character code that uniquely identifies a security, stable across renames. Used as the natural/business key for a stock; the DB also has a surrogate integer `id` (see migration history below). |
| **Screener.in** | A popular Indian equity research site. Scraped (not an official API) for fundamentals: quarterly/annual P&L, balance sheet, cash flow, shareholding pattern, peer comparison. |
| **OHLCV** | Open/High/Low/Close/Volume — the standard shape of one day's trading data for a security. |
| **EQ series** | NSE marks each listed instrument with a "series" code; `EQ` means ordinary equity (as opposed to bonds, ETFs, etc.). Ingestion filters Bhav Copy rows down to `EQ` only. |
| **FY (Financial Year)** | Indian FY runs April–March, not January–December. `QuarterlyResult.getPeriod()` computes the FY label from a period-end date, bumping the year by one if the month is April or later. |

## Repo layout

```
stock-data-service/
  src/main/java/.../stock_data_service/
    controller/    REST endpoints (thin — delegate to service/)
    service/       business logic
    dao/           Spring Data JPA repositories
    entity/        JPA entities (one per table)
    dto/           request/response shapes that aren't entities
    ingestion/     the two @Component ingestion jobs (Java path)
    config/        WebClient, Flyway, CORS, startup banner
    migration/     one Java-based Flyway migration (V5, TimescaleDB)
  src/main/resources/
    application.properties
    db/migration/  SQL Flyway migrations (V1–V4)
  scripts/         Python ingestion scripts (cron path) — see below
nse-mcp/
  server.py        registers all tools, plus the raw-SQL escape hatch
  db.py            the actual query executor (read-only enforcement lives here)
  tools/           one module per tool category (prices, fundamentals, screener)
```

## Two ingestion paths — and why both exist

This is the single most confusing thing about the project if you haven't looked at it in a while, so it's worth spelling out.

**Java path** (`ingestion/DailyPriceIngestionJob.java`, `ingestion/ScreenerIngestionJob.java`): triggered on demand via REST (`POST /api/prices/ingest`, `POST /api/screener/ingest/{symbol}`). Good for manual backfills, testing, and one-off re-ingestion of a single stock.

**Python path** (`scripts/daily_ingestion.py`, `scripts/catchup_ingestion.py`): the actual scheduled pipeline, run via macOS `cron`/`launchd` rather than Spring's `@Scheduled`. `scheduler/MarketDataScheduler.java` has its `@Scheduled` annotation **deliberately commented out** — the code comment there explains this was a lighter-weight choice for a personal single-machine setup than keeping a JVM alive as a long-running scheduler. `catchup_ingestion.py` in particular is designed to run on login/wake-from-sleep and backfill whatever trading days were missed while the machine was asleep — something a naive cron job can't do on a laptop that isn't always on.

Both paths write to the same tables using the same upsert pattern (`ON CONFLICT ... DO UPDATE`), so they're safe to interleave or re-run.

`scripts/bhav_loader.py` + `scripts/bulk_bhav_downloader.py` are a separate, third use case: bulk historical backfill from a directory of already-downloaded Bhav Copy files, rather than fetching one date at a time.

## Database schema — the one migration worth understanding

Flyway migrations run automatically on startup (`db/migration/V1`–`V4`, plus `migration/V5__timescaledb.java`). The important one is **V3**: originally every child table (`daily_prices`, `quarterly_results`, `corporate_actions`, `shareholding_patterns`, `stock_peers`) used `isin` (a `VARCHAR(12)`) as its foreign key to `stocks`. V3 added a surrogate integer `id` to `stocks`, backfilled a `stock_id` column on every child table, and dropped the old `isin` columns — because integer joins are meaningfully faster than varchar joins once `daily_prices` has millions of rows. `stocks.isin` itself is untouched and remains the natural/external key (still unique, just no longer the primary key).

If you ever write a new script that touches these tables, use `stock_id`, not `isin` — the `isin` columns on child tables no longer exist.

## Request lifecycle — one example, traced end to end

`GET /api/stocks/symbol/TCS`:

1. `StockController.findStockBySymbol("TCS")` — thin, just delegates
2. `StockService.getStockBySymbol("TCS")` — calls the DAO, unwraps the `Optional`
3. `StockDAO.findStockBySymbol("TCS")` — a Spring Data JPA **derived query method**: the method name itself (`findStockBySymbol`) is parsed into `SELECT * FROM stocks WHERE symbol = ?`, no SQL or `@Query` needed
4. Hibernate maps the result row onto a `Stock` entity
5. Jackson serializes the entity to JSON for the HTTP response — `@JsonIgnore` on `Stock.dailyPrices`/`Stock.corporateActions` prevents Jackson from trying to lazily fetch and serialize those huge collections

See `docs/SPRING_BOOT_EXPLAINER.md` for what each annotation along that path actually does.

## MCP server — how it plugs in

`nse-mcp` doesn't call the Spring Boot API at all — it connects to Postgres directly with `psycopg2`. Every tool function builds a SQL string and hands it to `execute_readonly_sql()` in `db.py`, which is the single enforcement point: rejects non-`SELECT`/`WITH` statements, blocks write keywords, caps rows, times out long queries. See `nse-mcp/README.md` for the tool catalog and example prompts.

## Where to start reading, if you have 15 minutes

1. `README.md` (root) — quick start
2. `stock-data-service/implementation.md` — original design doc / rationale
3. `stock-data-service/.../entity/Stock.java` and `DailyPrice.java` — the two most central entities
4. `stock-data-service/.../ingestion/DailyPriceIngestionJob.java` — the clearest example of the ingestion pattern
5. `nse-mcp/server.py` + `nse-mcp/db.py` — the whole MCP server is genuinely small; read it in one sitting
