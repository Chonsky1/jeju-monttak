"""E6. 반출 검사 — 지금은 뼈대만 있다.

모든 출력(화면·파일·외부 AI)은 이 함수를 지난다(AGENTS.md 4절).

'10 미만 불가'는 적용하지 않는다(11/19 팀 결정, docs/04 §4): 운영진 답변상 최종 결과값 기준이고,
내보내는 값은 증감률·차이(%p)뿐이다. 역산 방지는 금액 미출력·사장님이 고른 기간(3·6·12개월) 하나, 최신 달 기준으로 한다.
지금 검사하는 것:
- 보류 결과에 수치가 남아 있지 않은지 (남아 있으면 지우고 실패 처리)
"""

from .contracts import STATUS_HOLD, ExportCheck

REASON_HOLD_HAS_NUMBERS = "HOLD_HAS_NUMBERS"


def export_check(result):
    """결과를 검사해 result.export_check를 채우고 result를 돌려준다."""
    reasons = []

    if result.status == STATUS_HOLD and any(
        v is not None for v in (result.my_change_pct, result.area_change_pct, result.gap_pp)
    ):
        result.my_change_pct = result.area_change_pct = result.gap_pp = None
        reasons.append(REASON_HOLD_HAS_NUMBERS)

    result.export_check = ExportCheck(passed=not reasons, reasons=reasons)
    return result
