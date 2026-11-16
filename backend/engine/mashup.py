"""E2·E3. 허브 매쉬업 원본 → 동네·업종 월 합계 (backend/engine/설계_기능명세.md 2부).

허브 매쉬업 "제주 예비창업자를 위한 업종별 카드 매출과 매장수"(공개 데이터) 전용이다.
센터 v02는 단위(법정동)와 열이 달라 별도 함수로 만든다.

지키는 것 (설계 문서 3부 점검 결과):
- 동네는 "시도명 읍면동명"으로 구분한다. 제주시·서귀포시 월평동이 따로 있다 (SH-011).
- 같은 달에 데이터기준일자가 여러 개면 가장 최근 기준일자의 행만 쓴다.
  _20 파일에 2020-04가 두 벌 들어 있다 (BE-014).
- '전체'류 값이 분류 열에 나타나면 중복 합산 위험으로 멈춘다 (docs/04 규칙 8).
- 매장수는 시·업종·월 단위라 쓰지 않는다 (D5).
- 결측을 0으로 바꾸지 않는다. 행이 없는 달은 시계열에 넣지 않는다.
- 원본 행을 출력·로그로 남기지 않는다.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .csv_io import iter_csv_rows
from .errors import MASHUP_SUBTOTAL_FOUND, EngineError
from .normalize import parse_amount, parse_ym

# 쓰는 열. _17은 이용자수·이용건수가 더 있지만 E1이 남는 열을 허용한다.
MASHUP_COLUMNS = (
    "년월", "시도명", "읍면동명", "업종코드", "업종명",
    "이용자 구분", "관광구분", "연령대", "성별", "이용금액", "데이터기준일자",
)
CATEGORY_COLUMNS = ("이용자 구분", "관광구분", "연령대", "성별")
# 이 값이 분류 열에 나오면 소계 행으로 보고 멈춘다. 팀이 다르게 정하면 여기만 고친다.
SUBTOTAL_VALUES = frozenset({"전체", "합계", "소계"})
SOURCE = "hub_mashup"


def make_area(city, dong):
    """동네 이름: "시도명 읍면동명" (예: "제주시 연동"). area 형식은 팀 합의 필요(SH-011)."""
    return f"{city.strip()} {dong.strip()}"


@dataclass
class MashupRecord:
    """매쉬업 한 행을 정리한 것. 분류 열은 합산에만 쓰여 담지 않는다."""

    ym: str
    area: str
    biz_cd: str
    biz_nm: str
    amount: Decimal  # 빈 칸이면 None
    base_date: str


def iter_mashup_records(path):
    """E2. 매쉬업 파일 하나를 한 줄씩 MashupRecord로 바꾼다."""
    for line, row in iter_csv_rows(path, MASHUP_COLUMNS):
        for col in CATEGORY_COLUMNS:
            if (row.get(col) or "").strip() in SUBTOTAL_VALUES:
                raise EngineError(MASHUP_SUBTOTAL_FOUND, line=line)
        yield MashupRecord(
            ym=parse_ym(row["년월"], line),
            area=make_area(row["시도명"], row["읍면동명"]),
            biz_cd=row["업종코드"].strip(),
            biz_nm=row["업종명"].strip(),
            amount=parse_amount(row["이용금액"], line),
            base_date=row["데이터기준일자"].strip(),
        )


@dataclass
class AreaSeries:
    """E3 결과: 동네 하나·업종 하나의 월 합계."""

    area: str
    biz_cd: str
    biz_nm: str
    months: dict  # {ym: Decimal 또는 None(그 달 안에 빈 금액이 있음)}


def build_area_series(paths, biz_cd, areas):
    """E3. 매쉬업 파일들에서 지정한 업종·동네들의 월 합계를 만든다.

    반환: {area: AreaSeries}. 데이터가 하나도 없는 동네는 months가 빈 사전이다.
    """
    wanted = set(areas)
    # 기준일자 판단은 업종·동네와 관계없이 그 달의 모든 행으로 한다(달 단위로 다시 올린 것이므로).
    dates_by_month = defaultdict(set)
    # (ym, base_date) -> area -> [합계, 빈 금액 있음]
    sums = defaultdict(lambda: defaultdict(lambda: [Decimal(0), False]))
    biz_nm = ""

    for path in paths:
        for rec in iter_mashup_records(path):
            dates_by_month[rec.ym].add(rec.base_date)
            if rec.biz_cd != biz_cd or rec.area not in wanted:
                continue
            biz_nm = biz_nm or rec.biz_nm
            cell = sums[(rec.ym, rec.base_date)][rec.area]
            if rec.amount is None:
                cell[1] = True
            else:
                cell[0] += rec.amount

    result = {a: AreaSeries(area=a, biz_cd=biz_cd, biz_nm=biz_nm, months={}) for a in areas}
    for ym, dates in dates_by_month.items():
        latest = max(dates)
        for area, (total, has_blank) in sums.get((ym, latest), {}).items():
            result[area].months[ym] = None if has_blank else total
    return result
