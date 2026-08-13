"""Shopee Open Platform v2 client: my-shop-scoped data only (categories, sales performance).

Competitor/market data is out of scope for this API and out of scope for this
module - that's collectors/search_collector.py's job via storefront crawling.
"""
import logging
import sys
from pathlib import Path
from typing import Optional

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.init_db import get_connection, init_db  # noqa: E402
from shopee_openapi.auth import ShopeeAuth  # noqa: E402

logger = logging.getLogger(__name__)


class ShopeeShopClient:
    """Client for Shopee Open Platform v2 shop-scoped endpoints."""

    def __init__(self, auth: Optional[ShopeeAuth] = None):
        self.auth = auth or ShopeeAuth()

    def _get(self, api_path: str, extra_params: Optional[dict] = None) -> dict:
        params = self.auth.build_signed_params(api_path)
        if extra_params:
            params.update(extra_params)
        url = f"{self.auth.base_url}{api_path}"
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if data.get("error"):
            raise RuntimeError(f"Shopee API error on {api_path}: {data.get('message', data)}")
        return data

    def fetch_categories(self, language: str = "en") -> list[dict]:
        """Fetch the category tree for this shop's marketplace."""
        data = self._get("/api/v2/product/get_category", {"language": language})
        return data.get("response", {}).get("category_list", [])

    def sync_categories(self, country: str, language: str = "en") -> int:
        """Fetch categories and upsert into the categories table (source='openapi').

        Intended to run on a weekly cadence (e.g. via cron calling this module's
        __main__ block, or scheduling this function directly). Only meaningful for
        countries whose config has use_official_category_api=true (this API is
        shop-scoped, so it only sees the seller account's own market).
        """
        categories = self.fetch_categories(language=language)
        conn = get_connection()
        try:
            with conn:
                for cat in categories:
                    conn.execute(
                        """
                        INSERT INTO categories (category_id, country, category_name, parent_id, source, updated_at)
                        VALUES (?, ?, ?, ?, 'openapi', datetime('now'))
                        ON CONFLICT (category_id, country) DO UPDATE SET
                            category_name = excluded.category_name,
                            parent_id = excluded.parent_id,
                            source = 'openapi',
                            updated_at = datetime('now')
                        """,
                        (
                            cat["category_id"],
                            country,
                            cat.get("display_category_name") or cat.get("original_category_name"),
                            cat.get("parent_category_id") or None,
                        ),
                    )
        finally:
            conn.close()

        logger.info("Synced %d categories for %s (source=openapi)", len(categories), country)
        return len(categories)

    def fetch_sales_performance(self, *args, **kwargs):
        """Placeholder for a future shop sales-performance lookup (e.g. get_shop_performance)."""
        raise NotImplementedError("Sales performance lookup not yet implemented")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_db()
    client = ShopeeShopClient()
    synced = client.sync_categories("SG")
    logger.info("Done: %d SG categories synced via Open Platform API", synced)
