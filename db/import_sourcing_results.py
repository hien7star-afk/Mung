"""Import a 도매매/도매꾹 sourcing export (.xlsx) into the products table.

The sourcing crawler runs locally (not in this repo) and hands off its
results as an .xlsx export with a header row containing (at least):
카테고리, 검색키워드, 마켓, 상품번호, 상품명, 원산지, 단가(원), 상품URL,
최소구매수량(MOQ), 배송비부담, 배송비(원), 판매자ID, 썸네일URL.

Only 검색키워드 (-> keyword), 마켓+상품번호 (-> product_id), and 단가(원)+배송비(원)
(-> target_price_krw) are used here; the rest of the export isn't part of the
research agent's input contract.

target_price_krw = landed_cost_krw / (1 - MARGIN_PCT), i.e. a fixed margin
(rather than a fixed markup) over cost. Kept as a constant so it can be tuned
without touching the import logic.
"""
import logging
import sys
from pathlib import Path
from typing import Dict, List

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.init_db import get_connection, init_db  # noqa: E402

logger = logging.getLogger(__name__)

MARGIN_PCT = 0.30

REQUIRED_HEADERS = ["검색키워드", "마켓", "상품번호", "단가(원)", "배송비(원)"]


def _read_rows(xlsx_path: Path) -> List[Dict]:
    wb = load_workbook(xlsx_path, data_only=True)
    ws = wb.worksheets[0]

    rows_iter = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(rows_iter)]
    missing = [h for h in REQUIRED_HEADERS if h not in header]
    if missing:
        raise ValueError(f"Sourcing export {xlsx_path} is missing expected column(s): {missing}")
    col = {name: header.index(name) for name in header}

    rows = []
    for values in rows_iter:
        if values is None or all(v is None for v in values):
            continue
        rows.append({name: values[idx] for name, idx in col.items()})
    return rows


def import_sourcing_results(xlsx_path: Path) -> int:
    rows = _read_rows(xlsx_path)

    conn = get_connection()
    try:
        with conn:
            for row in rows:
                product_id = f"{row['마켓']}-{row['상품번호']}"
                landed_cost_krw = float(row["단가(원)"] or 0) + float(row["배송비(원)"] or 0)
                target_price_krw = landed_cost_krw / (1 - MARGIN_PCT)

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
                    (product_id, row["검색키워드"], target_price_krw),
                )
    finally:
        conn.close()

    logger.info("Imported %d product(s) from %s (status=COLLECTED, margin=%.0f%%)", len(rows), xlsx_path, MARGIN_PCT * 100)
    return len(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if len(sys.argv) < 2:
        print("Usage: python3 -m db.import_sourcing_results <path-to-sourcing-export.xlsx>")
        sys.exit(1)

    init_db()
    import_sourcing_results(Path(sys.argv[1]))
