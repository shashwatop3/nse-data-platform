-- V2: Add screener.in data fields
-- New columns on stocks, new quarterly_results columns, new tables for peers & shareholding

-- ── stocks table: add screener overview fields ────────────────────────────────
ALTER TABLE stocks
    ADD COLUMN IF NOT EXISTS bse_code          VARCHAR(20),
    ADD COLUMN IF NOT EXISTS nse_code          VARCHAR(20),
    ADD COLUMN IF NOT EXISTS screener_slug     VARCHAR(100),  -- screener.in URL slug, e.g. "RELIANCE" or "20MICRONS"
    ADD COLUMN IF NOT EXISTS market_cap        NUMERIC(20, 2),
    ADD COLUMN IF NOT EXISTS current_price     NUMERIC(12, 2),
    ADD COLUMN IF NOT EXISTS high_52w          NUMERIC(12, 2),
    ADD COLUMN IF NOT EXISTS low_52w           NUMERIC(12, 2),
    ADD COLUMN IF NOT EXISTS stock_pe          NUMERIC(10, 2),
    ADD COLUMN IF NOT EXISTS book_value        NUMERIC(12, 2),
    ADD COLUMN IF NOT EXISTS dividend_yield    NUMERIC(8, 4),
    ADD COLUMN IF NOT EXISTS roce              NUMERIC(8, 2),
    ADD COLUMN IF NOT EXISTS roe               NUMERIC(8, 2),
    ADD COLUMN IF NOT EXISTS face_value        NUMERIC(10, 2),
    ADD COLUMN IF NOT EXISTS about             TEXT,
    ADD COLUMN IF NOT EXISTS website           VARCHAR(255),
    ADD COLUMN IF NOT EXISTS screener_id       INTEGER;

-- ── quarterly_results table: replace old columns with screener-aligned ones ───
-- Income statement
ALTER TABLE quarterly_results
    ADD COLUMN IF NOT EXISTS sales              BIGINT,
    ADD COLUMN IF NOT EXISTS expenses           BIGINT,
    ADD COLUMN IF NOT EXISTS operating_profit   BIGINT,
    ADD COLUMN IF NOT EXISTS opm                NUMERIC(8, 2),
    ADD COLUMN IF NOT EXISTS other_income       BIGINT,
    ADD COLUMN IF NOT EXISTS tax_percent        NUMERIC(8, 2),
    ADD COLUMN IF NOT EXISTS eps                NUMERIC(12, 4);

-- Balance sheet (annual)
ALTER TABLE quarterly_results
    ADD COLUMN IF NOT EXISTS equity_capital     BIGINT,
    ADD COLUMN IF NOT EXISTS borrowings         BIGINT,
    ADD COLUMN IF NOT EXISTS other_liabilities  BIGINT,
    ADD COLUMN IF NOT EXISTS total_liabilities  BIGINT,
    ADD COLUMN IF NOT EXISTS cwip               BIGINT,
    ADD COLUMN IF NOT EXISTS investments        BIGINT,
    ADD COLUMN IF NOT EXISTS other_assets       BIGINT;

-- Cash flow
ALTER TABLE quarterly_results
    ADD COLUMN IF NOT EXISTS net_cash_flow      BIGINT;

-- Ratios
ALTER TABLE quarterly_results
    ADD COLUMN IF NOT EXISTS debtor_days            NUMERIC(10, 2),
    ADD COLUMN IF NOT EXISTS inventory_days         NUMERIC(10, 2),
    ADD COLUMN IF NOT EXISTS days_payable           NUMERIC(10, 2),
    ADD COLUMN IF NOT EXISTS cash_conversion_cycle  NUMERIC(10, 2),
    ADD COLUMN IF NOT EXISTS working_capital_days   NUMERIC(10, 2),
    ADD COLUMN IF NOT EXISTS roce                   NUMERIC(8, 2);

-- ── shareholding_patterns table ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS shareholding_patterns (
    isin                VARCHAR(12)    NOT NULL REFERENCES stocks(isin),
    period              VARCHAR(20)    NOT NULL,   -- e.g. "Dec 2024"
    promoters           NUMERIC(8, 2),
    fii                 NUMERIC(8, 2),
    dii                 NUMERIC(8, 2),
    public_holding      NUMERIC(8, 2),
    others              NUMERIC(8, 2),
    no_of_shareholders  BIGINT,
    PRIMARY KEY (isin, period)
);

CREATE INDEX IF NOT EXISTS idx_shareholding_isin ON shareholding_patterns(isin);

-- ── stock_peers table ─────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS stock_peers (
    id              BIGSERIAL       PRIMARY KEY,
    isin            VARCHAR(12)     NOT NULL REFERENCES stocks(isin),
    peer_name       VARCHAR(255),
    peer_symbol     VARCHAR(50),
    cmp             NUMERIC(12, 2),
    pe              NUMERIC(10, 2),
    market_cap      NUMERIC(20, 2),
    div_yield       NUMERIC(8, 4),
    np_qtr          NUMERIC(16, 2),
    qtr_profit_var  NUMERIC(10, 2),
    sales_qtr       NUMERIC(16, 2),
    qtr_sales_var   NUMERIC(10, 2),
    roce            NUMERIC(8, 2),
    updated_at      TIMESTAMPTZ     DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_stock_peers_isin ON stock_peers(isin);