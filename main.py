"""Orchestrates one research run: config -> collect -> analyze -> persist.

    keyword + country --> config/<country>.json
                       --> collectors.search_collector.collect_search_results()
                       --> analysis.stats_calculator.calculate_stats()
                       --> db: search_results (raw) + market_research (aggregate)

The judgment/Gate Agent downstream reads market_research; this module owns
writing to it.
"""
import argparse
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


def load_config(country_code: str) -> dict:
    path = CONFIG_DIR / f"{country_code.lower()}.json"
    if not path.exists():
        raise FileNotFoundError(f"No config for country '{country_code}' at {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_search_results(conn: sqlite3.Connection, keyword: str, country_code: str, results: List[Dict]) -> None:
    with conn:
        conn.executemany(
            """
            INSERT INTO search_results
                (keyword, country_code, name, price, sales_est, review_count, rating, seller_location)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    keyword, country_code, r.get("name"), r.get("price"), r.get("sales_est"),
                    r.get("review_count"), r.get("rating"), r.get("seller_location"),
                )
                for r in results
            ],
        )


def save_market_research(
    conn: sqlite3.Connection, keyword: str, country_code: str, my_target_price: float, stats: Dict
) -> int:
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO market_research
                (keyword, country_code, my_target_price, avg_price, min_price, max_price,
                 avg_sales_est, avg_review_count, avg_rating, price_position_pct,
                 competition_level, sample_size)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                keyword, country_code, my_target_price,
                stats["avg_price"], stats["min_price"], stats["max_price"],
                stats["avg_sales_est"], stats["avg_review_count"], stats["avg_rating"],
                stats["price_position_pct"], stats["competition_level"], stats["sample_size"],
            ),
        )
        return cursor.lastrowid


def research_product(keyword: str, country_code: str, my_target_price: float) -> Dict:
    """Run one full research cycle for a single keyword/country and persist the result."""
    config = load_config(country_code)

    results = collect_search_results(keyword, config)
    if not results:
        logger.warning("No search results for '%s' in %s; skipping stats/DB write", keyword, country_code)
        return {}

    stats = calculate_stats(results, my_target_price)

    conn = get_connection()
    try:
        save_search_results(conn, keyword, country_code, results)
        market_research_id = save_market_research(conn, keyword, country_code, my_target_price, stats)
    finally:
        conn.close()

    logger.info(
        "Research complete for '%s' (%s): market_research_id=%d competition_level=%s",
        keyword, country_code, market_research_id, stats["competition_level"],
    )
    return stats


def main():
    parser = argparse.ArgumentParser(description="Shopee competitor research agent")
    parser.add_argument("--keyword", required=True, help="Product keyword to research")
    parser.add_argument("--country", required=True, choices=["SG", "VN"], help="Target Shopee market")
    parser.add_argument("--target-price", type=float, required=True, help="Planned selling price, in the market's local currency")
    args = parser.parse_args()

    init_db()
    research_product(args.keyword, args.country.upper(), args.target_price)


if __name__ == "__main__":
    main()
