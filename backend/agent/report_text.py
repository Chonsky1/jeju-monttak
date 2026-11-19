"""G8. 결과·보류 문장 (로컬 템플릿, BE-015 기본안).

입력은 export_check를 거친 ComparisonResult다. 새 숫자를 계산하지 않는다(부호·단위 붙이기만).
LLM 문장(text·why) 검사 함수 safe_text()도 여기 둔다. 금지 표현 목록은 fallback/banned_phrases.json 하나다.
"""

import re

from ..engine.contracts import STATUS_COMPARABLE, STATUS_REFERENCE_ONLY
from . import slots

DIGITS = re.compile(r"[0-9０-９]")  # 아스키·전각 숫자. 한글 수사("삼 개월")는 못 막는다(길이 제한으로 위험을 줄임)

REFERENCE_FIRST = "참고로만 보세요. 내 매출과 비교 데이터의 기준이 달라요."
LIMIT_CHANGES_UNKNOWN = "최근 가게 변화 여부를 확인하지 못했어요."
NOT_EXPORTABLE = "반출 검사를 통과하지 못해 숫자를 보여 드릴 수 없어요."


def banned_phrases():
    return slots.load("fallback/banned_phrases.json")["phrases"]


def has_banned(text):
    return any(p in text for p in banned_phrases())


def safe_text(text, max_len):
    """LLM 문장을 써도 되는지: 문자열, 비어 있지 않음, 길이 이하, 숫자 없음, 금지 표현 없음."""
    return (
        isinstance(text, str)
        and 0 < len(text.strip()) <= max_len
        and not DIGITS.search(text)
        and not has_banned(text)
    )


def _ym(ym):
    return f"{ym[:4]}-{ym[4:]}"


def _pct(value):
    return f"{value:+.1f}"


def _tail(result):
    """한계 전부 + 출처(name은 engine이 준 화면용 이름)."""
    lines = list(result.limits)
    for s in result.sources:
        lines.append(f"출처: {s['name']} ({s['period']}, 단위 {s['unit']})")
    return lines


def final_hold(hold_reasons):
    """최종 보류 문장(B6). supplement.json의 headline·need만 쓴다. 수치를 넣지 않는다(D2).

    hold_reasons는 코드 글자 또는 comparison의 {code, side} 항목. 원인 쪽 문장(final_by_side)이 있으면 그것을 쓴다(SH-033).
    """
    table = slots.load("fallback/supplement.json")
    rules = []
    for r in hold_reasons:
        code, side = (r, None) if isinstance(r, str) else (r["code"], r.get("side"))
        rule = table["rules"].get(code)
        if rule is not None:
            rule = rule.get("final_by_side", {}).get(side, rule)
            if rule not in rules:
                rules.append(rule)
    tpl = table["final_hold"]
    if not rules:
        return [tpl["plain"]]
    return [
        tpl["reason"].format(headline=" ".join(r["headline"] for r in rules)),
        tpl["need"].format(need=", ".join(r["need"] for r in rules)),
    ]


def switch_limits(area_wider=False, biz_wider=False):
    """기준이 다른 비교 자료로 바꿨을 때의 한계 문장(B6). 무엇이 넓은지는 호출하는 쪽(B4)이 등록표로 정한다."""
    table = slots.load("fallback/supplement.json")["switch_limits"]
    return [table[k] for k, on in (("area_wider", area_wider), ("biz_wider", biz_wider)) if on]


REASON_UNKNOWN = "이 결과만으로 이유는 알 수 없어요. 같은 기간 가게에 있었던 일(영업시간·메뉴·손님 변화 등)을 함께 떠올려 보세요."


def _verdict(m, a, g):
    """방향만 말하는 판정 문장(D3: 숫자·원인 없음). 로컬 고정 문장이며 외부 AI로 보내지 않는다."""
    if m == 0:
        return "내 가게 매출은 그대로예요."
    if m < 0:
        if a > 0:
            return "같은 기간 동네·업종은 늘었는데 내 가게는 줄었어요."
        if a == 0:
            return "같은 기간 동네·업종은 그대로인데 내 가게는 줄었어요."
        if g < 0:
            return "동네·업종도 줄었지만 내 가게가 더 많이 줄었어요."
        if g > 0:
            return "동네·업종 전체가 함께 줄었고, 내 가게는 그보다 덜 줄었어요."
        return "동네·업종과 같은 정도로 줄었어요."
    if a < 0:
        return "같은 기간 동네·업종은 줄었는데 내 가게는 늘었어요."
    if g > 0:
        return "동네·업종보다 내 가게가 더 많이 늘었어요."
    if g < 0:
        return "내 가게도 늘었지만 동네·업종보다는 덜 늘었어요."
    return "동네·업종과 같은 정도로 늘었어요."


def render_trend(result):
    """동네 흐름만 본 결과(area_trend, reference_only)를 문장으로. 내 가게 숫자는 없다."""
    if result.status != STATUS_REFERENCE_ONLY:
        return []
    if result.export_check is None or not result.export_check.passed:
        return [NOT_EXPORTABLE, *_tail(result)]
    p = result.period
    a = result.area_change_pct
    verdict = "늘었어요." if a > 0 else "줄었어요." if a < 0 else "그대로예요."
    return [
        f"같은 동네·업종 카드 이용액이 {verdict}",
        f"비교 기간: 직전 {_ym(p.prior[0])}~{_ym(p.prior[1])}, 최근 {_ym(p.recent[0])}~{_ym(p.recent[1])}",
        f"같은 동네·업종 카드 이용액: 최근 {result.span_months}개월이 직전 {result.span_months}개월보다 {_pct(a)}%",
        *_tail(result),
    ]


def render(result):
    """비교 결과(comparable·reference_only)를 보고서 문장 목록으로. 반출 검사를 못 지나면 숫자 문장을 만들지 않는다."""
    if result.status not in (STATUS_COMPARABLE, STATUS_REFERENCE_ONLY):
        return []
    sentences = []
    if result.status == STATUS_REFERENCE_ONLY:
        sentences.append(REFERENCE_FIRST)
    if result.export_check is not None and result.export_check.passed:
        p = result.period
        m, a, g = result.my_change_pct, result.area_change_pct, result.gap_pp
        if m is not None and a is not None:
            sentences.append(_verdict(m, a, g))
        sentences.append(
            f"비교 기간: 직전 {_ym(p.prior[0])}~{_ym(p.prior[1])}, 최근 {_ym(p.recent[0])}~{_ym(p.recent[1])}"
        )
        sentences.append(
            f"최근 {result.span_months}개월(내 가게) {_pct(m)}%, "
            f"같은 동네·업종 {_pct(a)}%, 차이 {_pct(g)}%p"
        )
        if m is not None and a is not None and (m < 0 or (g is not None and g < 0)):
            sentences.append(REASON_UNKNOWN)
    else:
        sentences.append(NOT_EXPORTABLE)
    return sentences + _tail(result)
