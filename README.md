# Shopee Research Agent

도매매/도매꾹에서 수집한 상품 후보에 대해 Shopee SG·VN 시장의 경쟁 현황을 조사·통계화하여
DB(`market_research`)에 저장한다. 이후 판정 Gate Agent가 이 데이터를 읽어 사용한다.

하나의 엔진 + 국가별 config 파일 구조. 국가 코드 분기(`if country == "SG"`)는 어디에도 없고,
모든 국가별 동작은 `config/<country>.json` 값으로 결정된다. 태국·말레이시아 확장 시
`config/th.json`, `config/my.json`만 추가하면 된다.

이 저장소는 프로젝트 시작 시점에 비어 있었으므로, 재사용할 기존 도매매/도매꾹 크롤링
유틸리티는 없었다. `collectors/common.py`가 그 공통 베이스(요청 헤더, 재시도/백오프)로,
이후 도매매/도매꾹 크롤러가 추가되면 이 모듈과 통합을 검토할 것.

## 데이터 소스 이원화

- **Shopee Open Platform API** (`shopee_openapi/`): 내 상점 데이터 + 카테고리ID 조회 전용.
  SG 셀러 계정으로만 동작. 경쟁사 검색은 이 API 범위 밖이라 시도하지 않는다.
- **크롤링** (`collectors/`): 경쟁사 시장데이터(가격/리뷰수/평점/판매량) 전용.

수집 방식이 바뀌어도 `db/schema.sql`의 스키마는 유지되도록 collector 레이어와
analysis/DB 레이어를 분리했다.

## 디렉토리 구조

```
config/                  # 국가별 설정 (도메인, 언어, 재시도/지연 파라미터 등)
  sg.json
  vn.json
db/
  schema.sql              # categories / search_results / market_research
  init_db.py               # SQLite 연결 + 스키마 초기화
  seed_manual_categories.py  # VN처럼 셀러 계정이 없는 국가의 수동 카테고리 입력
shopee_openapi/
  auth.py                  # HMAC-SHA256 서명, access/refresh token 자동 갱신
  shop_client.py            # 카테고리 조회 -> categories upsert (source='openapi')
collectors/
  common.py                 # 공통 요청 유틸 (헤더, 재시도, 지연)
  search_collector.py        # 경쟁사 검색 결과 수집 (크롤링)
analysis/
  stats_calculator.py        # 통계 계산 (market_research 컬럼과 1:1 대응)
main.py                     # config -> collect -> analyze -> DB 저장 오케스트레이션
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

## 사용법

```bash
# SG 카테고리 동기화 (주 1회 cron 대상)
python3 -m shopee_openapi.shop_client

# VN 카테고리 수동 입력 (셀러 계정 없음 -> source='manual')
python3 -m db.seed_manual_categories

# 개별 모듈 단독 테스트
python3 -m collectors.search_collector sg "phone case"
python3 -m analysis.stats_calculator

# 전체 오케스트레이션 (수집 -> 통계 -> DB 저장)
python3 main.py --keyword "phone case" --country SG --target-price 9.99
python3 main.py --keyword "ốp điện thoại" --country VN --target-price 50000
```

## DB 스키마

- `categories`: 국가별 카테고리 트리. `source`가 `openapi`(SG, 셀러 API)이거나
  `manual`(VN, 수동 입력)인지 구분.
- `search_results`: 크롤링으로 수집한 개별 경쟁상품 원시 데이터 (감사/재계산용).
- `market_research`: 키워드별 집계 통계 1행. Gate Agent가 소비하는 최종 테이블.
  `analysis.stats_calculator.calculate_stats()` 반환 dict와 컬럼이 1:1 대응한다.

`competition_level`(LOW/MID/HIGH) 임계값은 `analysis/stats_calculator.py`의
`COMPETITION_THRESHOLDS` 상수로 분리되어 있어 코드 로직을 건드리지 않고 튜닝 가능하다.
