-- V3: Add surrogate integer primary key to stocks; migrate all child tables to integer FK
-- Rationale: integer joins are faster than VARCHAR(12) joins at scale (5M+ daily_prices rows)

-- ── Step 1: Add id SERIAL to stocks ──────────────────────────────────────────
ALTER TABLE stocks ADD COLUMN IF NOT EXISTS id SERIAL;

-- Populate id for any rows where it might not be set (SERIAL handles new rows automatically)
-- Create a unique index to enforce uniqueness (will become the new PK)
ALTER TABLE stocks ADD CONSTRAINT stocks_id_unique UNIQUE (id);

-- Demote isin from PK to unique constraint
ALTER TABLE stocks DROP CONSTRAINT IF EXISTS stocks_pkey;
ALTER TABLE stocks ADD CONSTRAINT stocks_isin_unique UNIQUE (isin);
ALTER TABLE stocks ADD PRIMARY KEY (id);

-- ── Step 2: Add stock_id column to all child tables ───────────────────────────

-- daily_prices
ALTER TABLE daily_prices ADD COLUMN IF NOT EXISTS stock_id INTEGER;
UPDATE daily_prices dp SET stock_id = s.id FROM stocks s WHERE dp.isin = s.isin;
ALTER TABLE daily_prices ALTER COLUMN stock_id SET NOT NULL;

-- quarterly_results
ALTER TABLE quarterly_results ADD COLUMN IF NOT EXISTS stock_id INTEGER;
UPDATE quarterly_results qr SET stock_id = s.id FROM stocks s WHERE qr.isin = s.isin;
ALTER TABLE quarterly_results ALTER COLUMN stock_id SET NOT NULL;

-- corporate_actions
ALTER TABLE corporate_actions ADD COLUMN IF NOT EXISTS stock_id INTEGER;
UPDATE corporate_actions ca SET stock_id = s.id FROM stocks s WHERE ca.isin = s.isin;
ALTER TABLE corporate_actions ALTER COLUMN stock_id SET NOT NULL;

-- shareholding_patterns
ALTER TABLE shareholding_patterns ADD COLUMN IF NOT EXISTS stock_id INTEGER;
UPDATE shareholding_patterns sp SET stock_id = s.id FROM stocks s WHERE sp.isin = s.isin;
ALTER TABLE shareholding_patterns ALTER COLUMN stock_id SET NOT NULL;

-- stock_peers
ALTER TABLE stock_peers ADD COLUMN IF NOT EXISTS stock_id INTEGER;
UPDATE stock_peers sp SET stock_id = s.id FROM stocks s WHERE sp.isin = s.isin;
ALTER TABLE stock_peers ALTER COLUMN stock_id SET NOT NULL;

-- ── Step 3: Drop old isin-based PKs and FKs ───────────────────────────────────

-- daily_prices: drop old PK and isin FK
ALTER TABLE daily_prices DROP CONSTRAINT IF EXISTS daily_prices_pkey;
ALTER TABLE daily_prices DROP CONSTRAINT IF EXISTS daily_prices_isin_fkey;

-- quarterly_results: drop old PK and isin FK
ALTER TABLE quarterly_results DROP CONSTRAINT IF EXISTS quarterly_results_pkey;
ALTER TABLE quarterly_results DROP CONSTRAINT IF EXISTS quarterly_results_isin_fkey;

-- corporate_actions: drop old PK and isin FK
ALTER TABLE corporate_actions DROP CONSTRAINT IF EXISTS corporate_actions_pkey;
ALTER TABLE corporate_actions DROP CONSTRAINT IF EXISTS corporate_actions_isin_fkey;

-- shareholding_patterns: drop old PK and isin FK
ALTER TABLE shareholding_patterns DROP CONSTRAINT IF EXISTS shareholding_patterns_pkey;
ALTER TABLE shareholding_patterns DROP CONSTRAINT IF EXISTS shareholding_patterns_isin_fkey;

-- stock_peers: drop old isin FK
ALTER TABLE stock_peers DROP CONSTRAINT IF EXISTS stock_peers_isin_fkey;

-- ── Step 4: Add new integer FKs and composite PKs ────────────────────────────

-- daily_prices: new composite PK (stock_id, date) + FK
ALTER TABLE daily_prices ADD CONSTRAINT daily_prices_pkey PRIMARY KEY (stock_id, date);
ALTER TABLE daily_prices ADD CONSTRAINT daily_prices_stock_fkey FOREIGN KEY (stock_id) REFERENCES stocks(id);

-- quarterly_results: new composite PK (stock_id, period_end_date, period_type, report_type) + FK
ALTER TABLE quarterly_results ADD CONSTRAINT quarterly_results_pkey PRIMARY KEY (stock_id, period_end_date, period_type, report_type);
ALTER TABLE quarterly_results ADD CONSTRAINT quarterly_results_stock_fkey FOREIGN KEY (stock_id) REFERENCES stocks(id);

-- corporate_actions: new composite PK (stock_id, action_type, ex_date) + FK
ALTER TABLE corporate_actions ADD CONSTRAINT corporate_actions_pkey PRIMARY KEY (stock_id, action_type, ex_date);
ALTER TABLE corporate_actions ADD CONSTRAINT corporate_actions_stock_fkey FOREIGN KEY (stock_id) REFERENCES stocks(id);

-- shareholding_patterns: new composite PK (stock_id, period) + FK
ALTER TABLE shareholding_patterns ADD CONSTRAINT shareholding_patterns_pkey PRIMARY KEY (stock_id, period);
ALTER TABLE shareholding_patterns ADD CONSTRAINT shareholding_patterns_stock_fkey FOREIGN KEY (stock_id) REFERENCES stocks(id);

-- stock_peers: new FK
ALTER TABLE stock_peers ADD CONSTRAINT stock_peers_stock_fkey FOREIGN KEY (stock_id) REFERENCES stocks(id);

-- ── Step 5: Drop old isin columns from child tables ───────────────────────────
-- Keep isin on stocks as the external reconciliation key
ALTER TABLE daily_prices DROP COLUMN IF EXISTS isin;
ALTER TABLE quarterly_results DROP COLUMN IF EXISTS isin;
ALTER TABLE corporate_actions DROP COLUMN IF EXISTS isin;
ALTER TABLE shareholding_patterns DROP COLUMN IF EXISTS isin;
ALTER TABLE stock_peers DROP COLUMN IF EXISTS isin;

-- ── Step 6: Add performance indexes ──────────────────────────────────────────

-- Most common query pattern: prices for a stock ordered by date
CREATE INDEX IF NOT EXISTS idx_daily_prices_stock_date ON daily_prices(stock_id, date DESC);

-- Sector/industry screener queries
CREATE INDEX IF NOT EXISTS idx_stocks_sector ON stocks(sector);
CREATE INDEX IF NOT EXISTS idx_stocks_is_active ON stocks(is_active) WHERE is_active = true;

-- Fundamental screener
CREATE INDEX IF NOT EXISTS idx_quarterly_stock_period ON quarterly_results(stock_id, period_end_date DESC);

-- Corporate actions by stock
CREATE INDEX IF NOT EXISTS idx_corporate_actions_stock ON corporate_actions(stock_id, ex_date DESC);

-- Shareholding by stock
CREATE INDEX IF NOT EXISTS idx_shareholding_stock ON shareholding_patterns(stock_id);

-- Drop old isin-based indexes that are now redundant
DROP INDEX IF EXISTS idx_shareholding_isin;
DROP INDEX IF EXISTS idx_stock_peers_isin;

-- New stock_peers index using stock_id
CREATE INDEX IF NOT EXISTS idx_stock_peers_stock_id ON stock_peers(stock_id);
