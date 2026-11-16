# backend/engine/ — 계산 엔진 (담당: A)

집계, 비교, 보류 판정, 반출 검사를 합니다. Agent가 불러 쓰는 계산 부분입니다. Django를 import하지 않는 순수 Python으로 작성합니다(docs/00 16절).

상세 구조 설계·기능 명세(함수, 입력·출력, 보류 판정, DB 제안, 테스트): [설계_기능명세.md](설계_기능명세.md)

## 맡는 일

| 기능 | 내용 | 근거 문서 |
|---|---|---|
| 집계 | 정제 데이터를 지역·업종·월 단위로 합산 | [../docs/02_공통_계약.md](../../docs/02_공통_계약.md) |
| 비교 | 최근 3개월 합 vs 직전 3개월 합, 차이는 %p | [../docs/04_비교_규칙.md](../../docs/04_비교_규칙.md) |
| 보류 판정 | 보류 사유 7종과 고칠 방법 | [../docs/04_비교_규칙.md](../../docs/04_비교_규칙.md) |
| 반출 검사 | 10 미만 불가, 역산 불가, png·jpg만, 원본 행 출력 금지 | [../docs/00_프로젝트_지침.md](../../docs/00_프로젝트_지침.md) |
| 계산값 대조 | 손계산·다른 방법으로 기대값 확인 | `backend/tests/` |

## 규칙

- 입력은 정제 데이터 형식, 출력은 비교 결과 항목을 따릅니다.
- 분석 타당성 검사와 반출 가능 검사는 따로 합니다.
- 원본 행을 출력하는 코드를 쓰지 않습니다.
- 결측을 0으로 바꾸지 않습니다.

## 쓰는 법 (B·web용)

부르는 함수는 `diagnose()` 하나입니다. 돌려받는 `ComparisonResult`의 `to_dict()`가 docs/02 §2 모양입니다.

```python
from backend.engine.pipeline import diagnose
from backend.engine.errors import EngineError

try:
    result = diagnose(owner_csv_path, area_csv_path, "샘플동", "S00000", "card", is_sample=True)
    data = result.to_dict()          # 화면·agent로 넘길 값
except EngineError as e:
    e.code, e.line                   # 오류 코드와 줄 번호 (사용자 문구는 C가 코드별로)
```

- `owner_amount_kind`: `"card"`(카드 매출) → `comparable`, `"total"`(총매출) → `reference_only`. 값 이름은 B와 합의 필요.
- `is_sample=True`면 `limits`에 "샘플 기능 검증"이 붙습니다.
- 지역 파일은 월 합계 형식입니다. 가짜 값은 `backend/data/sample_area_series.csv`, 허브 실데이터는 아래 `prepare_hub`로 만듭니다.
- 동네 이름은 `"시도명 읍면동명"`(예: `"제주시 연동"`)입니다. 제주시·서귀포시 월평동이 따로 있습니다(SH-011).
- 반출 검사(`export_check.py`)는 뼈대만 있습니다. 10 미만·역산 검사는 BE-004 결정 후 추가합니다.

## 허브 매쉬업 → 월 합계 CSV 만들기 (개발용)

1. 제주데이터허브(jejudatahub.net/data/view/data/746)에서 매쉬업 원본 `_17`~`_21` 5개를 받아 `backend/data/raw/`에 넣습니다. 이 폴더는 git에 올라가지 않습니다.
2. 레포 루트에서 실행합니다. 업종·동네는 팀이 정합니다(BE-002, 후보는 [설계_기능명세.md](설계_기능명세.md) 3부).

```
python -m backend.engine.prepare_hub --biz I56111 --area "제주시 연동" --area "제주시 애월읍" --out backend/data/hub_area_series.csv
```

- 같은 달에 데이터기준일자가 여러 개면 최신 것만 씁니다(2020-04가 두 벌, BE-014).
- 화면에는 동네별 달 개수와 빠진 달만 나옵니다. 금액·원본 행은 나오지 않습니다.
- 동네 이름이 틀리면 "데이터 없음"이 나옵니다. 시도명을 빠뜨리지 않았는지 확인하세요.

## 테스트

레포 루트에서 실행합니다. 표준 라이브러리 `unittest`라 설치가 필요 없습니다.

```
python -m unittest discover -s backend/tests -t .
```

기대값은 [../tests/기대값_BE-003.md](../tests/기대값_BE-003.md)의 손 계산입니다.

## 할 일

1. 정제 데이터로 비교 한 건(정상)과 보류 한 건(4월 누락)을 끝까지 돌린다. (11/16)
2. 비교 규칙, 제주 전체 추세 기준선, 반출 검사를 만든다. (11/17)
3. 삭제 검증(원본·임시·결과·캐시)을 확인한다. (11/18)
