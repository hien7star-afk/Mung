-- Shopee research agent schema.
-- One engine, per-country config (config/<country>.json); country_code columns
-- keep SG/VN/future-country data in the same tables without code duplication.

-- Shopee category tree per country.
-- source='openapi' rows come from shopee_openapi/shop_client.py (weekly sync, SG has a seller account).
-- source='manual' rows are hand-entered (e.g. VN, which has no seller account to query categories with).
CREATE TABLE IF NOT EXISTS categories (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    country_code        TEXT NOT NULL,
    category_id         INTEGER NOT NULL,
    category_name       TEXT NOT NULL,
    parent_category_id  INTEGER,
    source              TEXT NOT NULL CHECK (source IN ('openapi', 'manual')),
    updated_at          TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (country_code, category_id)
);

CREATE INDEX IF NOT EXISTS idx_categories_country ON categories (country_code);

-- Raw competitor listings collected by collectors/search_collector.py (storefront crawling).
-- Kept separate from market_research so the aggregation logic in analysis/stats_calculator.py
-- can be recomputed or audited without re-crawling.
CREATE TABLE IF NOT EXISTS search_results (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword          TEXT NOT NULL,
    country_code     TEXT NOT NULL,
    name             TEXT NOT NULL,
    price            REAL,
    sales_est        INTEGER,
    review_count     INTEGER,
    rating           REAL,
    seller_location  TEXT,
    collected_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_search_results_keyword_country ON search_results (keyword, country_code);

-- Aggregated per-keyword market statistics. One row per research run; consumed by the
-- downstream judgment/Gate Agent to decide whether a product candidate is worth listing.
-- Columns mirror the dict returned by analysis/stats_calculator.calculate_stats() 1:1
-- (plus the keyword/country/price/collected_at context added by main.py).
CREATE TABLE IF NOT EXISTS market_research (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword             TEXT NOT NULL,
    country_code        TEXT NOT NULL,
    my_target_price     REAL NOT NULL,
    avg_price           REAL,
    min_price           REAL,
    max_price           REAL,
    avg_sales_est       REAL,
    avg_review_count    REAL,
    avg_rating          REAL,
    price_position_pct  REAL,
    competition_level   TEXT CHECK (competition_level IN ('LOW', 'MID', 'HIGH')),
    sample_size         INTEGER NOT NULL,
    collected_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_market_research_keyword_country ON market_research (keyword, country_code);
