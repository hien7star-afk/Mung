-- Shopee research agent schema.
-- One engine, per-country config (config/<country>.json); a `country` column on
-- every table keeps SG/VN/future-country data in the same tables without code
-- duplication or per-country tables.

-- Upstream input: product candidates collected from 도매매/도매꾹 by a local
-- sourcing crawler (its .xlsx export is loaded via db/import_sourcing_results.py).
-- This repo does not run that crawler; it only reads rows with status='COLLECTED'
-- and flips them to 'RESEARCH_COMPLETE' once every configured country has been
-- researched (see main.py). db/seed_sample_products.py inserts throwaway rows
-- for local testing when no real sourcing export is at hand.
--
-- target_price_krw is a single KRW figure (not per-country) because the
-- sourcing data is KRW-denominated; main.py converts it to each country's
-- local currency at research time via that country's config exchange_rate_to_krw.
CREATE TABLE IF NOT EXISTS products (
    product_id       TEXT PRIMARY KEY,
    keyword          TEXT NOT NULL,       -- search keyword to use against Shopee
    target_price_krw REAL NOT NULL,       -- planned selling price, in KRW
    status           TEXT NOT NULL DEFAULT 'COLLECTED',  -- COLLECTED / RESEARCH_COMPLETE
    updated_at       TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_products_status ON products (status);

-- Shopee category tree per country.
-- source='openapi' rows come from shopee_openapi/shop_client.py (weekly sync,
-- only for countries with a seller account, e.g. SG).
-- source='manual' rows are hand-entered via db/seed_manual_categories.py for
-- countries with no seller account to query categories with (e.g. VN).
CREATE TABLE IF NOT EXISTS categories (
    category_id   INTEGER NOT NULL,
    country       TEXT NOT NULL,
    category_name TEXT NOT NULL,
    parent_id     INTEGER,
    source        TEXT NOT NULL CHECK (source IN ('openapi', 'manual')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (category_id, country)
);

-- Raw competitor listings collected by collectors/search_collector.py (storefront
-- crawling). Kept separate from market_research so the aggregation logic in
-- analysis/stats_calculator.py can be recomputed or audited without re-crawling.
-- Not part of the Gate Agent's read contract; market_research is.
CREATE TABLE IF NOT EXISTS search_results (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id       TEXT,
    keyword          TEXT NOT NULL,
    country          TEXT NOT NULL,
    name             TEXT NOT NULL,
    price            REAL,
    sales_est        INTEGER,
    review_count     INTEGER,
    rating           REAL,
    seller_location  TEXT,
    collected_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_search_results_keyword_country ON search_results (keyword, country);

-- Aggregated per-product/per-country market statistics. One row per research
-- run; consumed by the downstream judgment/Gate Agent to decide whether a
-- product candidate is worth listing in a given market. Columns mirror the
-- dict returned by analysis/stats_calculator.calculate_stats() 1:1, aside from
-- product_id/country/keyword/collected_at which main.py attaches when persisting.
CREATE TABLE IF NOT EXISTS market_research (
    research_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id          TEXT,
    country              TEXT,
    keyword              TEXT,
    competitor_count     INTEGER,
    avg_price            REAL,
    min_price            REAL,
    max_price            REAL,
    avg_sales_est        INTEGER,
    avg_review_count     INTEGER,
    avg_rating           REAL,
    price_position_pct   REAL,
    competition_level    TEXT,   -- LOW/MID/HIGH
    collected_at          TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_market_research_product_country ON market_research (product_id, country);

-- My-shop sales performance, pulled via shopee_openapi (Open Platform API,
-- shop-scoped only - never populated by crawling). shopee_openapi/shop_client.py
-- has a placeholder fetch_sales_performance() this table is ready to receive
-- once that endpoint call is implemented.
CREATE TABLE IF NOT EXISTS shop_performance (
    shop_id     INTEGER,
    item_id     INTEGER,
    country     TEXT,
    sales_count INTEGER,
    revenue     REAL,
    updated_at  TIMESTAMP
);
