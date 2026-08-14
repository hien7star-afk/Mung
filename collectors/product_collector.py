"""Single-item detail collector: Shopee storefront item page, via crawling.

Complements search_collector.py, which returns a list-level overview per
keyword. This module fetches deeper detail for one competitor listing already
found by search_collector.py (e.g. the top few candidates worth a closer
look) - description length, stock, official-shop flag - things not present
in the search response.

Same rule as search_collector.py: country behavior comes entirely from the
config dict, no `if country == "SG"` branching.
"""
import logging
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collectors.common import request_with_retry  # noqa: E402

logger = logging.getLogger(__name__)


def collect_product_detail(item_id: int, shop_id: int, config: dict) -> Optional[dict]:
    """Fetch detail for one competitor listing found via search_collector.py.

    Returns a dict with keys: name, price, stock, sold_est, review_count,
    rating, is_official_shop, description_length. Returns None if the request
    ultimately fails or the item can't be parsed.
    """
    url = f"https://{config['shopee_domain']}/api/v4/item/get"
    params = {"itemid": item_id, "shopid": shop_id}

    data = request_with_retry(url, config, params=params)
    if not data:
        logger.error("No data returned for item %s/%s in %s", shop_id, item_id, config.get("country"))
        return None

    item = data.get("item")
    if not item:
        logger.warning("Malformed item detail for %s/%s in %s", shop_id, item_id, config.get("country"))
        return None

    price_divisor = config.get("price_divisor", 100000)
    raw_price = item.get("price")
    rating = item.get("item_rating") or {}

    return {
        "name": item.get("name"),
        "price": (raw_price / price_divisor) if raw_price is not None else None,
        "stock": item.get("stock"),
        "sold_est": item.get("historical_sold") if item.get("historical_sold") is not None else item.get("sold"),
        "review_count": item.get("cmt_count"),
        "rating": rating.get("rating_star"),
        "is_official_shop": bool(item.get("shopee_verified") or item.get("is_official_shop")),
        "description_length": len(item.get("description") or ""),
    }


if __name__ == "__main__":
    import json

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    country = sys.argv[1] if len(sys.argv) > 1 else "sg"
    test_shop_id = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    test_item_id = int(sys.argv[3]) if len(sys.argv) > 3 else 0

    config_path = Path(__file__).resolve().parent.parent / "config" / f"{country.lower()}.json"
    with open(config_path, "r", encoding="utf-8") as f:
        test_config = json.load(f)

    detail = collect_product_detail(test_item_id, test_shop_id, test_config)
    print(detail)
