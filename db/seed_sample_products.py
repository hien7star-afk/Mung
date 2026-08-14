"""Insert throwaway rows into the products table for local testing of main.py.

products is the upstream input contract: a separate 도매매/도매꾹 collection
agent is expected to populate it in production. Until that agent is wired up
to this DB, this script seeds a couple of COLLECTED rows so main.py's
end-to-end orchestration (product -> search -> stats -> market_research) can
be exercised.
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.init_db import get_connection, init_db  # noqa: E402

logger = logging.getLogger(__name__)

SAMPLE_PRODUCTS = [
    {"product_id": "sample-001", "keyword": "phone case", "target_price_krw": 14286},
    {"product_id": "sample-002", "keyword": "ốp điện thoại", "target_price_krw": 14286},
]


def seed_sample_products() -> int:
    conn = get_connection()
    try:
        with conn:
            for p in SAMPLE_PRODUCTS:
                conn.execute(
                    """
                    INSERT INTO products (product_id, keyword, target_price_krw, status)
                    VALUES (?, ?, ?, 'COLLECTED')
                    ON CONFLICT (product_id) DO UPDATE SET
                        keyword = excluded.keyword,
                        target_price_krw = excluded.target_price_krw,
                        status = 'COLLECTED',
                        updated_at = datetime('now')
                    """,
                    (p["product_id"], p["keyword"], p["target_price_krw"]),
                )
    finally:
        conn.close()

    logger.info("Seeded %d sample product(s) with status=COLLECTED", len(SAMPLE_PRODUCTS))
    return len(SAMPLE_PRODUCTS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_db()
    seed_sample_products()
