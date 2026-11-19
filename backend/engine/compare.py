"""E5. 비교·보류 판정 (docs/04 비교 규칙). compare(): 내 가게 vs 동네, trend(): 동네 흐름만.

- 공통 월 중 가장 최근 달을 끝으로 하는 연속 6개월을 쓴다. 앞 3개월 = 직전, 뒤 3개월 = 최근.
- 그 6개월에 빠진 달이 있으면 더 이전 기간으로 물러나지 않고 보류한다
  (docs/02 예시대로. "연속이 아닐 때 처리"는 팀 확인 필요, docs/04 §5).
- 증감률은 3개월 합끼리 비교한다. 월별 증감률 평균은 쓰지 않는다(규칙 4).
- 결측을 0으로 바꾸지 않는다(규칙 7).
"""

from decimal import ROUND_HALF_UP, Decimal

from .contracts import (
    HOLD_BASE_AMOUNT_NONPOSITIVE,
    HOLD_INSUFFICIENT_COMMON_MONTHS,
    HOLD_TOTAL_UNCERTAIN,
    STATUS_COMPARABLE,
    STATUS_HOLD,
    STATUS_REFERENCE_ONLY,
    ComparisonResult,
    HoldReason,
    Period,
)

WINDOW_MONTHS = 6
HALF = WINDOW_MONTHS // 2

# 증감률 반올림: 소수 첫째 자리, 사사오입. 팀 확인 필요(설계_기능명세 E5). 바꾸면 여기만 고친다.
PCT_STEP = Decimal("0.1")

# 사장님이 답한 매출 종류 (agent가 되물음으로 받아 넘김. 값 이름은 B와 합의 필요)
AMOUNT_KIND_CARD = "card"
AMOUNT_KIND_TOTAL = "total"

# 고칠 방법 초안 (docs/04 §3). 사용자 문구는 C가 다듬는다.
FIX_TEXT = {
    HOLD_INSUFFICIENT_COMMON_MONTHS: "내 매출과 비교 데이터가 함께 있는 6개월이 필요합니다. "
    "빠진 달의 매출을 채우거나, 기간이 겹치는 데이터를 고릅니다.",
    HOLD_TOTAL_UNCERTAIN: "비어 있거나 가려진 값이 있어 합계를 알 수 없습니다. "
    "값을 채우거나 다른 기간·지역을 고릅니다.",
    HOLD_BASE_AMOUNT_NONPOSITIVE: "기준이 되는 직전 3개월 합이 0 이하입니다. "
    "기간을 옮기거나 입력 값을 확인합니다.",
}

LIMIT_REFERENCE_ONLY = (
    "내 매출은 총매출(현금·배달 포함)이고 비교 데이터는 카드 이용액이라, 참고로만 비교합니다."
)

# 동네 흐름만 볼 때(trend). 내 매출이 없으므로 고칠 방법 문장이 다르다.
FIX_TEXT_TREND = {
    **FIX_TEXT,
    HOLD_INSUFFICIENT_COMMON_MONTHS: "이 동네·업종 데이터에 최근 연속 6개월이 없습니다. "
    "다른 동네나 업종을 고릅니다.",
}

LIMIT_TREND_ONLY = "사장님 매출 없이 동네·업종 흐름만 본 결과입니다. 우리 가게 상황은 알 수 없습니다."


def _shift_month(ym, delta):
    """'202105'에서 delta개월 이동한 연월."""
    year, month = int(ym[:4]), int(ym[4:])
    index = year * 12 + (month - 1) + delta
    return f"{index // 12:04d}{index % 12 + 1:02d}"


def _change_pct(prior_sum, recent_sum):
    pct = (recent_sum - prior_sum) / prior_sum * 100
    return pct.quantize(PCT_STEP, rounding=ROUND_HALF_UP)


def _hold(period, codes, fix_text=FIX_TEXT):
    return ComparisonResult(
        status=STATUS_HOLD,
        period=period,
        hold_reasons=[HoldReason(code=c, fix=fix_text[c]) for c in codes],
    )


def _ym(ym):
    return f"{ym[:4]}-{ym[4:]}"


def _months_fix(my_series, area_series, months=None):
    """INSUFFICIENT_COMMON_MONTHS 문장 끝에 붙일 사실: 내 파일에 없는 달, 또는 비교 자료가 있는 기간. 금액은 넣지 않는다(SH-024)."""
    if months is None:  # 겹치는 달이 하나도 없음
        if not area_series:
            return FIX_TEXT[HOLD_INSUFFICIENT_COMMON_MONTHS]
        return f"{FIX_TEXT[HOLD_INSUFFICIENT_COMMON_MONTHS]} 비교 자료가 있는 기간: {_ym(min(area_series))}~{_ym(max(area_series))}."
    missing = [_ym(m) for m in months if m not in my_series]
    if not missing:
        return FIX_TEXT[HOLD_INSUFFICIENT_COMMON_MONTHS]
    return f"{FIX_TEXT[HOLD_INSUFFICIENT_COMMON_MONTHS]} 내 파일에 없는 달: {', '.join(missing)}."


def _window(last):
    """last를 끝으로 하는 연속 6개월과 그 기간(Period)."""
    months = [_shift_month(last, d) for d in range(-(WINDOW_MONTHS - 1), 1)]
    period = Period(prior=(months[0], months[HALF - 1]), recent=(months[HALF], months[-1]))
    return months, period


def compare(my_series, area_series, owner_amount_kind):
    """내 시계열과 지역 시계열을 비교해 ComparisonResult를 돌려준다.

    시계열은 {연월: Decimal 또는 None}. limits·sources·export_check는 pipeline이 채운다.
    """
    if owner_amount_kind not in (AMOUNT_KIND_CARD, AMOUNT_KIND_TOTAL):
        raise ValueError("owner_amount_kind는 'card' 또는 'total'")

    common = set(my_series) & set(area_series)
    if not common:
        return _hold(None, [HOLD_INSUFFICIENT_COMMON_MONTHS],
                     {**FIX_TEXT, HOLD_INSUFFICIENT_COMMON_MONTHS: _months_fix(my_series, area_series)})

    months, period = _window(max(common))

    if any(m not in common for m in months):
        return _hold(period, [HOLD_INSUFFICIENT_COMMON_MONTHS],
                     {**FIX_TEXT, HOLD_INSUFFICIENT_COMMON_MONTHS: _months_fix(my_series, area_series, months)})

    if any(my_series[m] is None or area_series[m] is None for m in months):
        return _hold(period, [HOLD_TOTAL_UNCERTAIN])

    prior, recent = months[:HALF], months[HALF:]
    my_prior = sum(my_series[m] for m in prior)
    my_recent = sum(my_series[m] for m in recent)
    area_prior = sum(area_series[m] for m in prior)
    area_recent = sum(area_series[m] for m in recent)

    if my_prior <= 0 or area_prior <= 0:
        return _hold(period, [HOLD_BASE_AMOUNT_NONPOSITIVE])

    my_pct = _change_pct(my_prior, my_recent)
    area_pct = _change_pct(area_prior, area_recent)

    result = ComparisonResult(
        status=STATUS_COMPARABLE if owner_amount_kind == AMOUNT_KIND_CARD else STATUS_REFERENCE_ONLY,
        period=period,
        my_change_pct=my_pct,
        area_change_pct=area_pct,
        gap_pp=my_pct - area_pct,
    )
    if owner_amount_kind == AMOUNT_KIND_TOTAL:
        result.limits.append(LIMIT_REFERENCE_ONLY)
    return result


def trend(area_series):
    """동네·업종 시계열만으로 최근 3개월 합 vs 직전 3개월 합 증감률을 낸다(사장님 자료 없음).

    기간은 지역 데이터의 가장 최근 달을 끝으로 하는 연속 6개월. 보류 조건은 compare()와 같다.
    결과 status는 reference_only(계산됨) 또는 hold. my_change_pct·gap_pp는 항상 None.
    """
    if not area_series:
        return _hold(None, [HOLD_INSUFFICIENT_COMMON_MONTHS], FIX_TEXT_TREND)

    months, period = _window(max(area_series))

    if any(m not in area_series for m in months):
        return _hold(period, [HOLD_INSUFFICIENT_COMMON_MONTHS], FIX_TEXT_TREND)

    if any(area_series[m] is None for m in months):
        return _hold(period, [HOLD_TOTAL_UNCERTAIN], FIX_TEXT_TREND)

    area_prior = sum(area_series[m] for m in months[:HALF])
    area_recent = sum(area_series[m] for m in months[HALF:])
    if area_prior <= 0:
        return _hold(period, [HOLD_BASE_AMOUNT_NONPOSITIVE], FIX_TEXT_TREND)

    result = ComparisonResult(
        status=STATUS_REFERENCE_ONLY,
        period=period,
        area_change_pct=_change_pct(area_prior, area_recent),
    )
    result.limits.append(LIMIT_TREND_ONLY)
    return result
