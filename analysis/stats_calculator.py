"""Turn a list of raw competitor listings into the aggregate stats the Gate Agent judges on.

calculate_stats() returns a dict whose keys match the market_research table's
columns 1:1 (db/schema.sql), aside from product_id/country/keyword/collected_at
which main.py attaches when it persists the row.
"""
import logging
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Competition-level thresholds, kept as constants so they can be tuned without
# touching the scoring logic. Scored on two axes (listing count, avg review
# count), each contributing 0/1/2 points; the combined score maps to LOW/MID/HIGH.
COMPETITION_THRESHOLDS = {
    "count_low_max": 15,     # <= this many competing listings -> 0 pts on the count axis
    "count_high_min": 40,    # >= this many competing listings -> 2 pts on the count axis
    "review_low_max": 50,    # <= this avg review count -> 0 pts on the review axis
    "review_high_min": 500,  # >= this avg review count -> 2 pts on the review axis
}


def _avg(values: List[Optional[float]]) -> Optional[float]:
    clean = [v for v in values if v is not None]
    return sum(clean) / len(clean) if clean else None


def _axis_score(value: float, low_max: float, high_min: float) -> int:
    if value >= high_min:
        return 2
    if value <= low_max:
        return 0
    return 1


def classify_competition_level(competitor_count: int, avg_review_count: Optional[float]) -> str:
    """Weighted combination of listing count and avg review count -> LOW/MID/HIGH."""
    score = _axis_score(
        competitor_count, COMPETITION_THRESHOLDS["count_low_max"], COMPETITION_THRESHOLDS["count_high_min"]
    )
    score += _axis_score(
        avg_review_count or 0, COMPETITION_THRESHOLDS["review_low_max"], COMPETITION_THRESHOLDS["review_high_min"]
    )

    if score <= 1:
        return "LOW"
    if score <= 3:
        return "MID"
    return "HIGH"


def calculate_stats(results: List[Dict], my_target_price: float) -> Dict:
    """Aggregate collect_search_results() output into market_research-ready stats."""
    prices = [r["price"] for r in results if r.get("price") is not None]
    avg_price = _avg(prices)
    avg_review_count = _avg([r.get("review_count") for r in results])

    stats = {
        "avg_price": avg_price,
        "min_price": min(prices) if prices else None,
        "max_price": max(prices) if prices else None,
        "avg_sales_est": _avg([r.get("sales_est") for r in results]),
        "avg_review_count": avg_review_count,
        "avg_rating": _avg([r.get("rating") for r in results]),
        "price_position_pct": ((my_target_price - avg_price) / avg_price * 100) if avg_price else None,
        "competitor_count": len(results),
    }
    stats["competition_level"] = classify_competition_level(stats["competitor_count"], avg_review_count)

    logger.info(
        "Stats: competitor_count=%d avg_price=%s price_position_pct=%s competition_level=%s",
        stats["competitor_count"], stats["avg_price"], stats["price_position_pct"], stats["competition_level"],
    )
    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    sample_results = [
        {"price": 12.99, "sales_est": 4200, "review_count": 310, "rating": 4.7},
        {"price": 8.99, "sales_est": 1500, "review_count": 80, "rating": 4.3},
        {"price": 10.50, "sales_est": 900, "review_count": 45, "rating": 4.5},
    ]
    print(calculate_stats(sample_results, my_target_price=9.99))
