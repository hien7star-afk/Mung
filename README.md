# Shopee Research Agent

도매매/도매꾹에서 수집한 상품 후보에 대해 Shopee SG·VN 시장의 경쟁 현황을 조사·통계화하여
DB(`market_research`)에 저장한다. 이후 판정 Gate Agent가 이 데이터를 읽어 사용한다.

하나의 엔진 + 국가별 config 파일 구조. 국가 코드 분기(`if country == "SG"`)는 어디에도 없고,
모든 국가별 동작은 `config/<country>.json` 값으로 결정된다. 태국·말레이시아 확장 시
`config/th.json`, `config/my.json`만 추가하면 된다.

도매매/도매꾹 소싱 크롤러는 로컬에서 별도로 돌아가는 프로그램이라 이 저장소에는 없다.
그 결과물(.xlsx 소싱 export)을 `db/import_sourcing_results.py`로 읽어
`products` 테이블에 적재하는 것이 이 저장소 쪽의 연동 지점이다. `collectors/common.py`는
이 저장소 자체의 크롤링(경쟁사 검색) 공통 베이스(요청 헤더, 재시도/백오프)다.

## 데이터 소스 이원화

- **Shopee Open Platform API** (`shopee_openapi/`): 내 상점 데이터 + 카테고리ID 조회 전용.
  SG 셀러 계정으로만 동작. 경쟁사 검색은 이 API 범위 밖이라 시도하지 않는다.
- **크롤링** (`collectors/`): 경쟁사 시장데이터(가격/리뷰수/평점/판매량) 전용.

수집 방식이 바뀌어도 `db/schema.sql`의 `market_research`/`categories` 스키마는 유지되도록
collector 레이어와 analysis/DB 레이어를 분리했다.

## 디렉토리 구조

```
config/                  # 국가별 설정 (country, currency, shopee_domain, use_official_category_api,
  sg.json                 # exchange_rate_to_krw + 크롤링 튜닝 파라미터)
  vn.json
db/
  schema.sql               # products(입력) / categories / search_results / market_research / shop_performance
  init_db.py               # SQLite 연결 + 스키마 초기화 (재실행 안전)
  seed_manual_categories.py  # VN처럼 셀러 계정이 없는 국가의 수동 카테고리 입력
  seed_sample_products.py    # main.py 오케스트레이션 로컬 테스트용 샘플 상품 시딩
  import_sourcing_results.py  # 도매매/도매꾹 소싱 크롤러의 .xlsx export -> products 테이블 적재
shopee_openapi/
  auth.py                  # HMAC-SHA256 서명, access/refresh token 자동 갱신
  shop_client.py             # 카테고리 조회 -> categories upsert (source='openapi')
collectors/
  common.py                 # 공통 요청 유틸 (헤더, 재시도, 지연)
  search_collector.py        # 키워드 검색 결과 수집 (크롤링)
  product_collector.py        # 개별 경쟁상품 상세 수집 (크롤링, search_collector 보완)
analysis/
  stats_calculator.py        # 통계 계산 (market_research 컬럼과 1:1 대응)
main.py                     # products(COLLECTED) x config -> collect -> analyze -> DB 저장 오케스트레이션
data/
  vn_categories_manual.json   # VN 수동 카테고리ID 샘플 (실제 값으로 교체 필요)
```

## 설정

```bash
pip install -r requirements.txt
cp .env.example .env   # PARTNER_ID / PARTNER_KEY / SHOP_ID / ACCESS_TOKEN / REFRESH_TOKEN 채우기
python3 db/init_db.py  # DB 초기화 (DB_PATH, 기본값 data/shopee_research.db)
```

`ACCESS_TOKEN`/`REFRESH_TOKEN`은 최초 OAuth 인가 흐름으로 얻은 값을 `.env`에 넣어
시딩하는 용도이며, 이후 자동 갱신된 토큰은 `.env`가 아니라 `SHOPEE_TOKEN_STORE`
(기본값 `data/token_store.json`)에 저장된다.

## products 테이블 (입력 계약)

`main.py`는 `products` 테이블에서 `status='COLLECTED'` 행을 읽어 국가별
리서치를 수행하고, 완료되면 `status='RESEARCH_COMPLETE'`로 갱신한다.

`products`를 채우는 두 가지 경로:

- **실제 소싱 데이터**: 로컬 도매매/도매꾹 크롤러가 만든 `.xlsx` export를
  `python3 -m db.import_sourcing_results <path.xlsx>`로 임포트한다. 크롤러
  export의 필수 컬럼은 `검색키워드`, `마켓`, `상품번호`, `단가(원)`, `배송비(원)`.
  `product_id`는 `{마켓}-{상품번호}`, `keyword`는 `검색키워드`를 그대로 쓴다.
- **로컬 테스트용 더미 데이터**: 실제 export가 없을 때는
  `python3 -m db.seed_sample_products`로 더미 행을 넣어 `main.py`를 검증한다.

### KRW 원가 -> 국가별 목표 판매가 변환

소싱 데이터는 KRW 원가(단가+배송비)만 있고 국가별 통화가 아니므로,
`products.target_price_krw` 하나만 저장한다:

```
target_price_krw = (단가(원) + 배송비(원)) / (1 - MARGIN_PCT)   # MARGIN_PCT=0.30, db/import_sourcing_results.py
```

`main.py`가 국가별로 리서치할 때마다 그 국가의 `config/<country>.json`의
`exchange_rate_to_krw`로 로컬 통화로 환산해서 `calculate_stats()`에 넘긴다:

```
local_target_price = target_price_krw / config["exchange_rate_to_krw"]
```

`MARGIN_PCT`는 `db/import_sourcing_results.py`에 상수로 분리되어 있어 로직을
건드리지 않고 튜닝 가능하다.

## 사용법

```bash
# SG 카테고리 동기화 (주 1회 cron 대상, config/sg.json의 use_official_category_api=true)
python3 -m shopee_openapi.shop_client

# VN 수동 카테고리 입력 (셀러 계정 없음, config/vn.json의 use_official_category_api=false -> source='manual')
python3 -m db.seed_manual_categories

# 개별 모듈 단독 테스트
python3 -m collectors.search_collector sg "phone case"
python3 -m collectors.product_collector sg <shop_id> <item_id>
python3 -m analysis.stats_calculator

# 도매매/도매꾹 소싱 export(.xlsx) -> products 테이블 적재 (status=COLLECTED)
python3 -m db.import_sourcing_results ~/Downloads/domeggook_result_20260812.xlsx

# 로컬 테스트용 샘플 상품 시딩 (status=COLLECTED, 실제 export 없을 때)
python3 -m db.seed_sample_products

# 전체 오케스트레이션: COLLECTED 상품 x 전체 국가 config -> 수집 -> 통계 -> DB 저장 -> RESEARCH_COMPLETE
python3 main.py
```

## DB 스키마

- `products`: `db/import_sourcing_results.py`(또는 로컬 테스트용 `seed_sample_products.py`)가 채우는
  입력 테이블. `status`가 `COLLECTED`인 행만 리서치 대상. `target_price_krw`는 KRW 단일 통화로 저장되고,
  `main.py`가 국가별로 `exchange_rate_to_krw`를 적용해 로컬 통화로 환산한다.
- `categories`: 국가별 카테고리 트리. `source`가 `openapi`(SG, 셀러 API)이거나
  `manual`(VN, 수동 입력)인지 구분.
- `search_results`: 크롤링으로 수집한 개별 경쟁상품 원시 데이터 (감사/재계산용).
- `market_research`: 상품 x 국가별 집계 통계 1행. Gate Agent가 소비하는 최종 테이블.
  `analysis.stats_calculator.calculate_stats()` 반환 dict와 컬럼이 1:1 대응한다.
- `shop_performance`: 내 상점 판매실적(Open Platform API 전용). `shop_client.fetch_sales_performance()`가
  구현되면 이 테이블에 적재하는 용도로 미리 정의되어 있다.

`competition_level`(LOW/MID/HIGH) 임계값은 `analysis/stats_calculator.py`의
`COMPETITION_THRESHOLDS` 상수로 분리되어 있어 코드 로직을 건드리지 않고 튜닝 가능하다.
