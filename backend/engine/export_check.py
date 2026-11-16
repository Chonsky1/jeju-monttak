"""E6. 반출 검사 — 지금은 뼈대만 있다.

모든 출력(화면·파일·외부 AI)은 이 함수를 지난다(AGENTS.md 4절).

아직 구현하지 않은 것 (11/17 할 일):
- 10 미만 불가: 적용 대상(건수·금액·이용자 수) 팀 확인 필요 (BE-004)
- 역산 불가: 판정 방법 팀 확인 필요 (docs/04 §5)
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
