"""E4. 사장님 매출 정리, 그리고 이미 월 합계로 된 지역 시계열 정리.

월별 시계열은 {연월: 금액} 사전으로 나타낸다.
- 달이 사전에 없음  = 그 달 행 자체가 없음 → 보류 INSUFFICIENT_COMMON_MONTHS 재료
- 값이 None         = 행은 있는데 금액이 빈 칸 → 보류 TOTAL_UNCERTAIN 재료
결측을 0으로 바꾸지 않는다(docs/04 규칙 7).

허브 매쉬업 원본 정제(E2·E3)는 이 파일에 아직 없다. 지금은 월 합계로 정리된
지역 파일(backend/data/sample_area_series.csv 형식)만 읽는다.
"""

import re
from decimal import Decimal, InvalidOperation

from .errors import BAD_AMOUNT, BAD_YM, DUPLICATE_MONTH, EngineError

_YM_PATTERN = re.compile(r"^(\d{4})-?(\d{2})$")


def parse_ym(text, line=None):
    """'202104' 또는 '2021-04'를 '202104'로 바꾼다. ym 자료형은 팀 확인 필요(SH-002)."""
    match = _YM_PATTERN.match((text or "").strip())
    if not match or not 1 <= int(match.group(2)) <= 12:
        raise EngineError(BAD_YM, line=line)
    return match.group(1) + match.group(2)


def parse_amount(text, line=None):
    """금액 글자를 Decimal로 바꾼다. 빈 칸은 None(0 아님). 쉼표는 지운다."""
    cleaned = (text or "").strip().replace(",", "")
    if cleaned == "":
        return None
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise EngineError(BAD_AMOUNT, line=line) from None
    if not value.is_finite():
        raise EngineError(BAD_AMOUNT, line=line)
    return value


def _to_series(rows):
    series = {}
    for line, row in rows:
        ym = parse_ym(row.get("ym"), line)
        if ym in series:
            raise EngineError(DUPLICATE_MONTH, line=line)
        series[ym] = parse_amount(row.get("amount"), line)
    return series


def normalize_owner(rows):
    """사장님 CSV 행 → {연월: 금액 또는 None}."""
    return _to_series(rows)


def normalize_area_series(rows, area, biz_cd):
    """월 합계로 된 지역 파일 행 중 지정한 지역·업종만 → {연월: 금액 또는 None}.

    한 지역·업종·월에 한 줄만 있어야 한다. 두 줄이면 중복으로 보고 멈춘다
    ('전체' 행과 하위 행 중복 합산 금지, docs/04 규칙 8).
    """
    picked = [
        (line, row)
        for line, row in rows
        if (row.get("area") or "").strip() == area and (row.get("biz_cd") or "").strip() == biz_cd
    ]
    return _to_series(picked)
