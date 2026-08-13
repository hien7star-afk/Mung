"""Load hand-curated category IDs into the categories table (source='manual').

VN has no Shopee seller account, so its category IDs can't be pulled via the
Open Platform API like SG's can (see shopee_openapi/shop_client.py). Instead they
are looked up manually from Shopee's storefront and stored in a small JSON file
that this script upserts into the DB.
"""
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.init_db import get_connection, init_db  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_MAPPING_PATH = Path(__file__).resolve().parent.parent / "data" / "vn_categories_manual.json"


def seed_manual_categories(country_code: str, mapping_path: Path = DEFAULT_MAPPING_PATH) -> int:
    with open(mapping_path, "r", encoding="utf-8") as f:
        entries = json.load(f)

    conn = get_connection()
    try:
        with conn:
            for entry in entries:
                conn.execute(
                    """
                    INSERT INTO categories (country_code, category_id, category_name, parent_category_id, source, updated_at)
                    VALUES (?, ?, ?, ?, 'manual', datetime('now'))
                    ON CONFLICT (country_code, category_id) DO UPDATE SET
                        category_name = excluded.category_name,
                        parent_category_id = excluded.parent_category_id,
                        source = 'manual',
                        updated_at = datetime('now')
                    """,
                    (country_code, entry["category_id"], entry["category_name"], entry.get("parent_category_id")),
                )
    finally:
        conn.close()

    logger.info("Seeded %d manual categories for %s from %s", len(entries), country_code, mapping_path)
    return len(entries)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_db()
    mapping_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_MAPPING_PATH
    seed_manual_categories("VN", mapping_path)
