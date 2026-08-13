"""Competitor market-data collector: Shopee storefront search, via crawling (not the Open Platform API).

Country behavior (domain, language, price scaling, throttling) is driven entirely
by the config dict passed in (config/sg.json, config/vn.json, ...) - no
`if country == "SG"` branching. Adding a new market is a matter of adding a
config file, not touching this code.
"""
import logging
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collectors.common import request_with_retry  # noqa: E402

logger = logging.getLogger(__name__)


def _extract_item(entry: dict) -> Optional[dict]:
    """Normalize one raw search-result entry (item_basic wrapper varies by endpoint version)."""
    item = entry.get("item_basic") or entry.get("item") or entry
    if not item or "name" not in item:
        return None
    return item


def collect_search_results(keyword: str, config: dict) -> list[dict]:
    """Search Shopee for `keyword` in the market described by `config` and return normalized listings.

    Returns a list of dicts with keys: name, price, sales_est, review_count,
    rating, seller_location. Returns [] if the request ultimately fails.
    """
    url = f"{config['shopee_domain']}{config['search_api_path']}"
    params = {
        "by": "relevancy",
        "keyword": keyword,
        "limit": config.get("search_limit", 40),
        "newest": 0,
        "order": "desc",
        "page_type": "search",
        "scenario": "PAGE_GLOBAL_SEARCH",
        "version": 2,
    }

    data = request_with_retry(url, config, params=params)
    if not data:
        logger.error("No data returned for keyword '%s' in %s", keyword, config.get("country_code"))
        return []

    price_divisor = config.get("price_divisor", 100000)
    results = []
    for entry in data.get("items", []):
        item = _extract_item(entry)
        if item is None:
            logger.warning("Skipping malformed item for keyword '%s' in %s", keyword, config.get("country_code"))
            continue

        raw_price = item.get("price")
        rating = item.get("item_rating") or {}
        rating_count = rating.get("rating_count") or []

        results.append({
            "name": item.get("name"),
            "price": (raw_price / price_divisor) if raw_price is not None else None,
            "sales_est": item.get("historical_sold") if item.get("historical_sold") is not None else item.get("sold"),
            "review_count": item.get("cmt_count") if item.get("cmt_count") is not None else (rating_count[0] if rating_count else None),
            "rating": rating.get("rating_star"),
            "seller_location": item.get("shop_location"),
        })

    logger.info("Collected %d results for '%s' in %s", len(results), keyword, config.get("country_code"))
    return results


if __name__ == "__main__":
    import json

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    country = sys.argv[1] if len(sys.argv) > 1 else "sg"
    test_keyword = sys.argv[2] if len(sys.argv) > 2 else "phone case"

    config_path = Path(__file__).resolve().parent.parent / "config" / f"{country.lower()}.json"
    with open(config_path, "r", encoding="utf-8") as f:
        test_config = json.load(f)

    found = collect_search_results(test_keyword, test_config)
    print(f"{len(found)} results for '{test_keyword}' in {test_config['country_code']}")
    for r in found[:5]:
        print(r)
