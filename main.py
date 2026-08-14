"""Orchestrates a full research run over every COLLECTED product x every configured country.

    1. Load products with status='COLLECTED' from the products table
       (populated upstream by the 도매매/도매꾹 collection agent)
    2. Load every config/<country>.json
    3. For each product x each country: collectors.search_collector.collect_search_results()
    4. analysis.stats_calculator.calculate_stats()
    5. Insert one market_research row per product x country
    6. Flip the product's status to RESEARCH_COMPLETE once all countries are done

The judgment/Gate Agent downstream reads market_research; this module owns
writing to it.
"""
import json
import logging
import sqlite3
from pathlib import Path
from typing import Dict, List

from analysis.stats_calculator import calculate_stats
from collectors.search_collector import collect_search_results
from db.init_db import get_connection, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

CONFIG_DIR = Path(__file__).resolve().parent / "config"


def load_country_configs() -> Dict[str, dict]:
    """Load every config/<country>.json into {country: config}."""
    configs = {}
    for path in sorted(CONFIG_DIR.glob("*.json")):
        with open(path, "r", encoding="utf-8") as f:
            config = json.load(f)
        configs[config["country"]] = config
    if not configs:
        raise FileNotFoundError(f"No country configs found in {CONFIG_DIR}")
    return configs


def load_collected_products(conn: sqlite3.Connection) -> List[Dict]:
    rows = conn.execute(
        "SELECT product_id, keyword, target_price_krw FROM products WHERE status = 'COLLECTED'"
    ).fetchall()
    return [{"product_id": r[0], "keyword": r[1], "target_price_krw": r[2]} for r in rows]


def save_search_results(conn: sqlite3.Connection, product_id: str, keyword: str, country: str, results: List[Dict]) -> None:
    with conn:
        conn.executemany(
            """
            INSERT INTO search_results
                (product_id, keyword, country, name, price, sales_est, review_count, rating, seller_location)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    product_id, keyword, country, r.get("name"), r.get("price"), r.get("sales_est"),
                    r.get("review_count"), r.get("rating"), r.get("seller_location"),
                )
                for r in results
            ],
        )


def save_market_research(conn: sqlite3.Connection, product_id: str, keyword: str, country: str, stats: Dict) -> int:
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO market_research
                (product_id, country, keyword, competitor_count, avg_price, min_price, max_price,
                 avg_sales_est, avg_review_count, avg_rating, price_position_pct,
                 competition_level, collected_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """,
            (
                product_id, country, keyword, stats["competitor_count"],
                stats["avg_price"], stats["min_price"], stats["max_price"],
                stats["avg_sales_est"], stats["avg_review_count"], stats["avg_rating"],
                stats["price_position_pct"], stats["competition_level"],
            ),
        )
        return cursor.lastrowid


def mark_research_complete(conn: sqlite3.Connection, product_id: str) -> None:
    with conn:
        conn.execute(
            "UPDATE products SET status = 'RESEARCH_COMPLETE', updated_at = datetime('now') WHERE product_id = ?",
            (product_id,),
        )


def research_product(conn: sqlite3.Connection, product: Dict, configs: Dict[str, dict]) -> None:
    """Research one product across every configured country and persist the results."""
    product_id, keyword, target_price_krw = product["product_id"], product["keyword"], product["target_price_krw"]

    for country, config in configs.items():
        results = collect_search_results(keyword, config)
        if not results:
            logger.warning("No search results for product %s ('%s') in %s; skipping", product_id, keyword, country)
            continue

        save_search_results(conn, product_id, keyword, country, results)

        # Sourcing data is KRW-only; convert to this country's currency for the
        # apples-to-apples comparison against locally-priced competitor listings.
        local_target_price = target_price_krw / config["exchange_rate_to_krw"]
        stats = calculate_stats(results, local_target_price)
        research_id = save_market_research(conn, product_id, keyword, country, stats)

        logger.info(
            "Research complete for product %s ('%s') in %s: research_id=%d competition_level=%s",
            product_id, keyword, country, research_id, stats["competition_level"],
        )

    mark_research_complete(conn, product_id)
    logger.info("Product %s marked RESEARCH_COMPLETE", product_id)


def run() -> None:
    init_db()
    configs = load_country_configs()

    conn = get_connection()
    try:
        products = load_collected_products(conn)
        logger.info("Loaded %d COLLECTED product(s) to research across %d countr(y/ies)", len(products), len(configs))
        for product in products:
            research_product(conn, product, configs)
    finally:
        conn.close()


if __name__ == "__main__":
    run()
