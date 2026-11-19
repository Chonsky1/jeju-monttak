# backend/engine/ — 계산 엔진 (담당: A)

집계, 비교, 보류 판정, 반출 검사를 합니다. Agent가 불러 쓰는 계산 부분입니다. Django를 import하지 않는 순수 Python으로 작성합니다(docs/00 16절).

상세 구조 설계·기능 명세(함수, 입력·출력, 보류 판정, DB 제안, 테스트): [설계_기능명세.md](설계_기능명세.md)

## 맡는 일

| 기능 | 내용 | 근거 문서 |
|---|---|---|
| 집계 | 정제 데이터를 지역·업종·월 단위로 합산 | [../docs/02_공통_계약.md](../../docs/02_공통_계약.md) |
| 비교 | 최근 3개월 합 vs 직전 3개월 합, 차이는 %p | [../docs/04_비교_규칙.md](../../docs/04_비교_규칙.md) |
| 보류 판정 | 보류 사유 7종과 고칠 방법 | [../docs/04_비교_규칙.md](../../docs/04_비교_규칙.md) |
| 반출 검사 | 역산 불가, png·jpg만, 원본 행 출력 금지 (10 미만 불가는 적용 안 함(11/19 팀 결정, docs/04 §4)) | [../docs/00_프로젝트_지침.md](../../docs/00_프로젝트_지침.md) |
| 계산값 대조 | 손계산·다른 방법으로 기대값 확인 | `backend/tests/` |

## 규칙

- 입력은 정제 데이터 형식, 출력은 비교 결과 항목을 따릅니다.
- 분석 타당성 검사와 반출 가능 검사는 따로 합니다.
- 원본 행을 출력하는 코드를 쓰지 않습니다.
- 결측을 0으로 바꾸지 않습니다.

## 쓰는 법 (B·web용)

부르는 함수는 `pipeline.py`의 두 개뿐입니다. 돌려받는 `ComparisonResult`의 `to_dict()`가 docs/02 §2 모양입니다.

| 함수 | 언제 | 결과 `status` |
|---|---|---|
| `diagnose(owner_csv, area_csv, area, biz_cd, owner_amount_kind, *, is_sample)` | 사장님 매출 CSV가 있을 때 (내 가게 vs 동네) | `comparable` / `reference_only` / `hold` |
| `area_trend(area_csv, area, biz_cd, *, is_sample)` | 매출 자료가 없거나 "동네·업종 흐름만 보기" | `reference_only` / `hold` (`my_change_pct`·`gap_pp`는 항상 `None`) |

```python
from backend.engine.pipeline import diagnose
from backend.engine.errors import EngineError

try:
    result = diagnose(owner_csv_path, area_csv_path, "샘플동", "S00000", "card", is_sample=True)
    data = result.to_dict()          # 화면·agent로 넘길 값
except EngineError as e:
    e.code, e.line                   # 오류 코드와 줄 번호 (사용자 문구는 C가 코드별로)
```

```python
from backend.engine.pipeline import area_trend

result = area_trend(area_csv_path, "샘플동", "S00000", is_sample=True)
result.to_dict()["area_change_pct"]   # 동네 증감률 (샘플은 5.0)
```

- `owner_amount_kind`: `"card"`(카드 매출) → `comparable`, `"total"`(총매출) → `reference_only`. 값 이름은 B와 합의함(R02, 11/17).
- 업종 매핑 복수·지역 경계 불일치·개업/휴업/채널 변경 보류는 엔진이 받지 않습니다. agent가 `diagnose()` 전에 보류로 끝냅니다(R01, 11/17).
- `area_trend()` 결과에는 "사장님 매출 없이 동네·업종 흐름만 본 결과" 한계 문장이 항상 붙습니다. 결과 모양은 B 확인 필요(R03).
- `is_sample=True`면 `limits`에 "샘플 기능 검증"이 붙습니다.
- 지역 파일은 월 합계 형식입니다. 가짜 값은 `backend/data/sample_area_series.csv`, 허브 실데이터는 아래 `prepare_hub`로 만듭니다.
- 동네 이름은 `"시도명 읍면동명"`(예: `"제주시 연동"`)입니다. 제주시·서귀포시 월평동이 따로 있습니다(SH-011).
- 반출 검사(`export_check.py`)는 보류 결과의 수치를 지웁니다. 10 미만 불가는 적용 안 함(11/19 팀 결정, docs/04 §4). 역산 방지는 금액 미출력·최신 6개월 고정으로 합니다.

## 허브 매쉬업 → 월 합계 CSV 만들기 (개발용)

1. 제주데이터허브(jejudatahub.net/data/view/data/746)에서 매쉬업 원본 `_17`~`_21` 5개를 받아 `backend/data/raw/`에 넣습니다. 이 폴더는 git에 올라가지 않습니다.
2. 레포 루트에서 실행합니다. 업종·동네는 팀이 정합니다(BE-002, 후보는 [설계_기능명세.md](설계_기능명세.md) 3부).

```
python -m backend.engine.prepare_hub --biz I56111 --area "제주시 연동" --area "제주시 애월읍" --out backend/data/hub_area_series.csv
```

- 같은 달에 데이터기준일자가 여러 개면 최신 것만 씁니다(2020-04가 두 벌, BE-014).
- 화면에는 동네별 달 개수와 빠진 달만 나옵니다. 금액·원본 행은 나오지 않습니다.
- 동네 이름이 틀리면 "데이터 없음"이 나옵니다. 시도명을 빠뜨리지 않았는지 확인하세요.

## 업종 대응표 (BE-020)

`biz_map.json`(표)과 `biz_map.py`(읽는 함수)가 허브 매쉬업 세세분류 42개(KSIC), 허브 업종별 성별 카드 업종명, BC카드 큰 분류 5개를 잇습니다. 코드·이름만 있고 금액은 없습니다.

- 근거: 제주관광빅데이터플랫폼 BC카드 소비 데이터 "데이터 설명"의 "업종 분류 기준"(한국표준산업분류 11차 매핑, 5개 대분류). 각 줄 `note`에 공식 문구를 적었습니다
- `bc_of("I56111")` → `{"bc_cd": "I56000", "bc_nm": "음식점업", "confirmed": True}`. 운송업 4개(내항 여객·항공·버스·택시)는 공식 5개 대분류에 없어 `None`
- `code_of_name(이름)`: 성별 카드처럼 쉼표가 빠지거나 '?'로 깨진 이름도 대조
- `bc_code_of_name("음식점업")` → `I56000` (BC 변환기용)
- BC용 코드는 팀 정의 코드(KSIC 앞자리 + 000): 음식점업 `I56000`, 소매업 `G47000`, 숙박업 `I55000`, 예술스포츠여가업 `R91000`, 기타서비스업 `S96000`
- 공식 포함 목록에 이름이 있는 30개는 `basis: official`, `confirmed: true`. 이름이 없어 추정한 8개(종합 소매 2·건강보조식품·가스 충전·기타 스포츠시설·기타 오락·갬블링·전시 대행)는 `confirmed: false`
- 허브와 다른 점: 카페 `I56220`은 허브에서 소매업이지만 공식 기준은 음식점업, 여행사 `N75211`은 예술스포츠여가업, 임대업 2개는 기타서비스업

원본과 표가 맞는지 점검(개발용, 개수·업종 이름만 나옴):

```
python -m backend.engine.biz_map --hub <매쉬업 csv> --hub <…> --gender <성별 카드 csv> --bc <BC카드 csv>
```

## 테스트

레포 루트에서 실행합니다. 표준 라이브러리 `unittest`라 설치가 필요 없습니다.

```
python -m unittest discover -s backend/tests -t .
```

기대값은 [../tests/기대값_BE-003.md](../tests/기대값_BE-003.md)의 손 계산입니다.

## 할 일

1. ~~정제 데이터로 비교 한 건(정상)과 보류 한 건(4월 누락)을 끝까지 돌린다. (11/16)~~ 됨 (PR #4, 서버 경유는 PR #8)
2. 비교 규칙(됨), 동네 흐름 `area_trend()`(됨), 제주 전체 추세 기준선(허브 1048번 데이터 필요), 반출 검사(BE-004 결정 후). (11/17)
3. 삭제 검증(원본·임시·결과·캐시)을 확인한다. 서버 쪽은 PR #8에서 됨. (11/18)
