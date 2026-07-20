# Bloomberg Terminal Lite — Data Ingestion Service
## Implementation Plan

> **Goal:** Build a Spring Boot data ingestion & normalization service that acts as the foundation for a personal investment research platform focused on Indian markets (NSE/BSE).

---

## Project Overview

### Vision
A self-hosted data layer that continuously ingests, normalizes, and stores Indian stock market data — powering a future Bloomberg Terminal Lite with screener, portfolio tracker, fundamentals explorer, and news sentiment components.

### Architecture Summary

```
NSE Bhav Copy (CSV) ─┐
NSE India API        ├──► [Ingestion Service] ──► PostgreSQL ──► REST API
Yahoo Finance India  │         │                  (TimescaleDB)      │
Screener.in (scrape) │    @Scheduled Jobs                      ┌─────┴──────┐
NSE Announcements    │    Holiday Calendar                  Screener  Portfolio
RSS News Feeds       ┘    Dedup Logic                        News    Fundamentals
```

---

## Tech Stack

| Layer | Technology | Reason |
|---|---|---|
| Framework | Spring Boot 3.x | Core framework |
| Scheduling | Spring `@Scheduled` | Built-in, no extra deps |
| Batch ingestion | Spring Batch | Bulk historical CSV processing |
| ORM | Spring Data JPA + Hibernate | Standard persistence |
| Database | PostgreSQL + TimescaleDB | Time-series price data |
| HTTP Client | Spring WebClient (reactive) | Non-blocking API calls |
| Web Scraping | Jsoup | Screener.in HTML parsing |
| RSS Parsing | Rome library | News feed ingestion |
| Build | Maven | Standard Java build |
| Containerization | Docker + Docker Compose | Easy deployment |

---

## Data Sources

| Data Type | Source | Method | Frequency |
|---|---|---|---|
| Historical OHLCV | NSE Bhav Copy | Bulk CSV download | Once (backfill) |
| Daily price updates | NSE India API / Yahoo Finance `.NS` | REST polling | Daily 6:30 PM |
| Fundamentals | Screener.in | HTML scraping | Weekly Sunday |
| Corporate actions | NSE Announcements API | REST polling | Daily 7:00 PM |
| Index compositions | NSE India API | REST polling | Weekly Sunday |
| News headlines | MoneyControl / ET Markets RSS | RSS polling | Every 30 mins |
| NSE Holiday Calendar | NSE India API | REST fetch | Once per year |

---

## Database Schema

### Tables

```sql
-- Core stock master
CREATE TABLE stocks (
    symbol          VARCHAR(20) PRIMARY KEY,
    company_name    VARCHAR(255),
    isin            VARCHAR(20) UNIQUE,
    sector          VARCHAR(100),
    industry        VARCHAR(100),
    listing_date    DATE,
    is_fno          BOOLEAN DEFAULT FALSE,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- OHLCV price data (TimescaleDB hypertable)
CREATE TABLE daily_prices (
    symbol          VARCHAR(20) REFERENCES stocks(symbol),
    date            DATE NOT NULL,
    open            DECIMAL(12,2),
    high            DECIMAL(12,2),
    low             DECIMAL(12,2),
    close           DECIMAL(12,2),
    volume          BIGINT,
    delivery_volume BIGINT,
    PRIMARY KEY (symbol, date)
);
SELECT create_hypertable('daily_prices', 'date');

-- Fundamental snapshots
CREATE TABLE fundamentals (
    id              BIGSERIAL PRIMARY KEY,
    symbol          VARCHAR(20) REFERENCES stocks(symbol),
    snapshot_date   DATE NOT NULL,
    pe_ratio        DECIMAL(10,2),
    pb_ratio        DECIMAL(10,2),
    roe             DECIMAL(10,2),   -- Return on Equity %
    roce            DECIMAL(10,2),   -- Return on Capital Employed %
    debt_equity     DECIMAL(10,2),
    current_ratio   DECIMAL(10,2),
    revenue_ttm     BIGINT,          -- Trailing 12 months
    net_profit_ttm  BIGINT,
    eps_ttm         DECIMAL(10,2),
    market_cap      BIGINT,
    dividend_yield  DECIMAL(6,2),
    UNIQUE (symbol, snapshot_date)
);

-- Corporate actions
CREATE TABLE corporate_actions (
    id              BIGSERIAL PRIMARY KEY,
    symbol          VARCHAR(20) REFERENCES stocks(symbol),
    action_type     VARCHAR(50),     -- DIVIDEND, SPLIT, BONUS, RIGHTS
    ex_date         DATE,
    record_date     DATE,
    details         JSONB,           -- flexible payload per action type
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- News articles
CREATE TABLE news_articles (
    id              BIGSERIAL PRIMARY KEY,
    headline        TEXT NOT NULL,
    source          VARCHAR(100),
    url             TEXT UNIQUE,
    published_at    TIMESTAMPTZ,
    symbols         VARCHAR(20)[],   -- related stocks
    raw_content     TEXT,
    fetched_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Index compositions
CREATE TABLE index_compositions (
    index_name      VARCHAR(100),
    symbol          VARCHAR(20) REFERENCES stocks(symbol),
    effective_date  DATE,
    weight          DECIMAL(6,4),    -- % weight in index
    PRIMARY KEY (index_name, symbol, effective_date)
);

-- NSE trading holidays
CREATE TABLE trading_holidays (
    holiday_date    DATE PRIMARY KEY,
    description     VARCHAR(255),
    year            INT
);

-- Ingestion audit log
CREATE TABLE ingestion_log (
    id              BIGSERIAL PRIMARY KEY,
    job_name        VARCHAR(100),
    status          VARCHAR(20),     -- SUCCESS, FAILED, SKIPPED
    records_fetched INT,
    records_inserted INT,
    error_message   TEXT,
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ
);
```

---

## Project Structure

```
bloomberg-lite-ingestion/
├── src/main/java/com/bloomberglite/
│   ├── BloombergLiteApplication.java
│   ├── config/
│   │   ├── SchedulerConfig.java
│   │   ├── WebClientConfig.java
│   │   └── BatchConfig.java
│   ├── domain/
│   │   ├── Stock.java
│   │   ├── DailyPrice.java
│   │   ├── Fundamental.java
│   │   ├── CorporateAction.java
│   │   ├── NewsArticle.java
│   │   └── TradingHoliday.java
│   ├── repository/
│   │   ├── StockRepository.java
│   │   ├── DailyPriceRepository.java
│   │   ├── FundamentalRepository.java
│   │   ├── CorporateActionRepository.java
│   │   └── NewsArticleRepository.java
│   ├── ingestion/
│   │   ├── price/
│   │   │   ├── BhavCopyIngestionJob.java      # Bulk historical backfill
│   │   │   └── DailyPriceIngestionJob.java    # Daily scheduled update
│   │   ├── fundamental/
│   │   │   └── FundamentalIngestionJob.java   # Screener.in scraper
│   │   ├── corporate/
│   │   │   └── CorporateActionIngestionJob.java
│   │   ├── news/
│   │   │   └── NewsIngestionJob.java          # RSS feed parser
│   │   └── holiday/
│   │       └── HolidayCalendarIngestionJob.java
│   ├── scheduler/
│   │   └── MarketDataScheduler.java           # All @Scheduled triggers
│   ├── normalizer/
│   │   ├── PriceNormalizer.java               # Raw → domain model
│   │   ├── FundamentalNormalizer.java
│   │   └── NewsNormalizer.java
│   ├── api/
│   │   ├── StockController.java
│   │   ├── PriceController.java
│   │   ├── FundamentalController.java
│   │   └── NewsController.java
│   └── util/
│       ├── HolidayChecker.java
│       └── DeduplicationUtil.java
├── src/main/resources/
│   ├── application.yml
│   └── db/migration/                          # Flyway migrations
│       ├── V1__create_stocks.sql
│       ├── V2__create_daily_prices.sql
│       ├── V3__create_fundamentals.sql
│       └── V4__create_news.sql
├── docker-compose.yml
└── pom.xml
```

---

## Implementation Phases

### Phase 1 — Foundation (Week 1)
**Goal:** Project setup, database, stock master

- [ ] Initialize Spring Boot project (Spring Web, JPA, Batch, Scheduler, Flyway)
- [ ] Set up Docker Compose with PostgreSQL + TimescaleDB
- [ ] Write Flyway migrations for all tables
- [ ] Create JPA entities and repositories
- [ ] Implement `StockMasterIngestionJob` — fetch all NSE-listed symbols and populate `stocks` table
- [ ] Implement `HolidayCalendarIngestionJob` — fetch NSE holiday list for current year
- [ ] Basic health check REST endpoint (`GET /api/health`)

**Deliverable:** Running app, populated `stocks` and `trading_holidays` tables.

---

### Phase 2 — Historical Price Backfill (Week 2)
**Goal:** 5+ years of OHLCV data in DB

- [ ] Download NSE Bhav Copy CSV files (2019–present) — can be done manually once
- [ ] Implement `BhavCopyIngestionJob` using Spring Batch
  - ItemReader: parse CSV files from a local directory
  - ItemProcessor: normalize, validate, map to `DailyPrice`
  - ItemWriter: bulk upsert to PostgreSQL
- [ ] Add idempotency — skip dates already in DB
- [ ] Validate TimescaleDB hypertable performance on ~5M rows
- [ ] REST endpoint: `GET /api/prices/{symbol}?from=&to=`

**Deliverable:** Full historical price data queryable via REST.

---

### Phase 3 — Automated Daily Price Updates (Week 2–3)
**Goal:** DB stays current automatically after market close

- [ ] Implement `DailyPriceIngestionJob`
  - Fetch end-of-day data from NSE India API for all active stocks
  - Fallback to Yahoo Finance `.NS` if NSE API fails
- [ ] Implement `MarketDataScheduler` with cron: `0 30 18 * * MON-FRI`
- [ ] Add `HolidayChecker` guard — skip job on NSE holidays
- [ ] Add `IngestionLog` entry per job run (success/failure/records)
- [ ] Alerting: log to console (Telegram integration optional later)

**Deliverable:** Prices auto-update every weekday at 6:30 PM without manual intervention.

---

### Phase 4 — Fundamentals Ingestion (Week 3)
**Goal:** PE, ROE, ROCE, debt ratios stored per stock per week

- [ ] Implement `FundamentalIngestionJob` using Jsoup
  - Log into Screener.in (session-based, store cookies)
  - Iterate tracked stocks (start with Nifty 500)
  - Parse fundamental table per stock page
  - Store snapshot with date in `fundamentals` table
- [ ] Handle rate limiting — add polite delays between requests (2–3 sec)
- [ ] Schedule: `0 0 0 * * SUN` (Sunday midnight)
- [ ] REST endpoint: `GET /api/fundamentals/{symbol}`

**Deliverable:** Weekly fundamental snapshots for Nifty 500 stocks.

---

### Phase 5 — Corporate Actions & News (Week 4)
**Goal:** Dividends, splits, and news headlines flowing in

- [ ] Implement `CorporateActionIngestionJob`
  - Fetch from NSE Announcements API
  - Parse and classify: DIVIDEND / SPLIT / BONUS / RIGHTS
  - Store with ex-date and record-date
  - Schedule: `0 0 19 * * MON-FRI`
- [ ] Implement `NewsIngestionJob` using Rome RSS library
  - Sources: MoneyControl Markets RSS, ET Markets RSS, LiveMint RSS
  - Deduplicate by URL
  - Extract mentioned stock symbols from headline (simple keyword match)
  - Schedule: `fixedRate = 1800000` (every 30 mins)
- [ ] REST endpoints:
  - `GET /api/corporate-actions/{symbol}`
  - `GET /api/news?symbol=&from=`

**Deliverable:** Live news feed and corporate action history queryable.

---

### Phase 6 — REST API Polish (Week 4–5)
**Goal:** Clean API surface for future components to consume

- [ ] Standardize response envelope: `{ status, data, timestamp }`
- [ ] Global exception handler with meaningful error messages
- [ ] Pagination on all list endpoints
- [ ] Basic API key auth (single key in `application.yml` for personal use)
- [ ] Swagger/OpenAPI documentation (`springdoc-openapi`)
- [ ] Key endpoints:
  - `GET /api/stocks` — list all tracked stocks with filters
  - `GET /api/stocks/{symbol}` — full stock profile
  - `GET /api/prices/{symbol}` — OHLCV with date range
  - `GET /api/fundamentals/{symbol}` — latest + historical snapshots
  - `GET /api/news` — paginated news with symbol filter
  - `GET /api/corporate-actions/{symbol}` — action history
  - `GET /api/indices/{indexName}/constituents` — index composition
  - `GET /api/ingestion/status` — last run status per job

**Deliverable:** Documented, authenticated REST API ready for component integration.

---

### Phase 7 — Hardening & Deployment (Week 5)
**Goal:** Runs reliably unattended on your machine / server

- [ ] Docker Compose setup: app + PostgreSQL/TimescaleDB
- [ ] Flyway auto-migration on startup
- [ ] Graceful shutdown — running jobs complete before stop
- [ ] Retry logic on failed ingestion (exponential backoff, max 3 retries)
- [ ] Ingestion dashboard endpoint: `GET /api/admin/jobs` — shows last run, next run, status
- [ ] Environment-based config (`application-dev.yml`, `application-prod.yml`)
- [ ] README with setup instructions

**Deliverable:** One `docker-compose up` and the entire system runs and self-maintains.

---

## Scheduling Summary

```java
@Component
public class MarketDataScheduler {

    // Daily price update — weekdays after market close
    @Scheduled(cron = "0 30 18 * * MON-FRI")
    public void dailyPriceUpdate() { ... }

    // Corporate actions — weekdays evening
    @Scheduled(cron = "0 0 19 * * MON-FRI")
    public void corporateActionsUpdate() { ... }

    // News — every 30 minutes
    @Scheduled(fixedRate = 1800000)
    public void newsUpdate() { ... }

    // Fundamentals — weekly Sunday midnight
    @Scheduled(cron = "0 0 0 * * SUN")
    public void fundamentalsUpdate() { ... }

    // Holiday calendar — 1st Jan each year
    @Scheduled(cron = "0 0 6 1 1 *")
    public void refreshHolidayCalendar() { ... }

    // Index compositions — weekly Sunday 1 AM
    @Scheduled(cron = "0 0 1 * * SUN")
    public void indexCompositionUpdate() { ... }
}
```

---

## Future Components (Plug into this service)

Once this ingestion layer is stable, each component below is a separate Spring Boot service or module that simply calls this service's REST API:

| Component | What it consumes |
|---|---|
| **Stock Screener** | `/api/fundamentals` + `/api/stocks` with filter params |
| **Portfolio Tracker** | `/api/prices` for P&L calculation |
| **News Sentiment** | `/api/news` + NLP model (FinBERT) |
| **Fundamentals Explorer** | `/api/fundamentals` historical snapshots |
| **Watchlist Alerts** | `/api/prices` + threshold logic |

---

## Dependencies (pom.xml)

```xml
<!-- Core -->
<dependency>spring-boot-starter-web</dependency>
<dependency>spring-boot-starter-data-jpa</dependency>
<dependency>spring-boot-starter-webflux</dependency>     <!-- WebClient -->
<dependency>spring-boot-starter-batch</dependency>
<dependency>spring-boot-starter-security</dependency>   <!-- API key auth -->

<!-- Database -->
<dependency>postgresql</dependency>
<dependency>flyway-core</dependency>

<!-- Scraping & Parsing -->
<dependency>jsoup</dependency>                           <!-- HTML scraping -->
<dependency>rome</dependency>                            <!-- RSS parsing -->

<!-- Utilities -->
<dependency>springdoc-openapi-starter-webmvc-ui</dependency>  <!-- Swagger -->
<dependency>lombok</dependency>
```

---

## Key Design Decisions

**Idempotency first** — Every ingestion job checks if data already exists before inserting. Safe to restart or re-run anytime.

**Normalization layer** — Raw API responses pass through a `Normalizer` before hitting the DB. Isolates schema changes from source changes.

**Single DB, multiple schemas** — All components share one PostgreSQL instance. Keeps it simple for personal use; can split later if needed.

**Scraping as last resort** — NSE official APIs are preferred. Screener.in scraping is only used for fundamentals where no free API exists.

**Personal use scope** — No multi-tenancy, no user management. Single API key in config. Keep it simple.

---

## Estimated Timeline

| Phase | Duration | Cumulative |
|---|---|---|
| Phase 1 — Foundation | 1 week | Week 1 |
| Phase 2 — Historical Backfill | 1 week | Week 2 |
| Phase 3 — Daily Automation | 3–4 days | Week 2–3 |
| Phase 4 — Fundamentals | 4–5 days | Week 3 |
| Phase 5 — Corporate Actions & News | 4–5 days | Week 4 |
| Phase 6 — API Polish | 3–4 days | Week 4–5 |
| Phase 7 — Hardening | 3–4 days | Week 5 |

**Total: ~5 weeks** for a production-ready data foundation.

---

*Last updated: April 2026*