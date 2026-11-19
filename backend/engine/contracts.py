"""docs/02 공통 계약의 비교 결과 형식을 코드로 고정한다.

B(agent)와 C(화면)는 이 형식만 보고 일한다. 항목을 바꾸려면 docs/02를 먼저 팀 합의로 고친다.
Django를 import하지 않는다(docs/00 16-2).
"""

from dataclasses import dataclass, field
from decimal import Decimal

# 판정 3가지 (docs/04 §2)
STATUS_COMPARABLE = "comparable"
STATUS_REFERENCE_ONLY = "reference_only"
STATUS_HOLD = "hold"

# 보류 사유 코드 (docs/02 §3, 이름은 팀 확인 필요 SH-002)
HOLD_INSUFFICIENT_COMMON_MONTHS = "INSUFFICIENT_COMMON_MONTHS"
HOLD_MULTIPLE_BIZ_MAPPING = "MULTIPLE_BIZ_MAPPING"
HOLD_AREA_BOUNDARY_MISMATCH = "AREA_BOUNDARY_MISMATCH"
HOLD_BASE_AMOUNT_NONPOSITIVE = "BASE_AMOUNT_NONPOSITIVE"
HOLD_TOTAL_UNCERTAIN = "TOTAL_UNCERTAIN"
HOLD_STATUS_OR_CHANNEL_CHANGE = "STATUS_OR_CHANNEL_CHANGE"
HOLD_DUPLICATE_OR_CONFLICT = "DUPLICATE_OR_CONFLICT"
HOLD_NO_AREA_DATA = "NO_AREA_DATA"  # 고른 동네·업종의 비교 자료가 한 달도 없음(공통 월 부족과 구분, SH-033)


@dataclass
class HoldReason:
    """보류 사유 하나: 코드와 고칠 방법."""

    code: str
    fix: str
    # 보류 원인 쪽(SH-033): owner(내 파일에 빠진 달), period(내 기간과 비교 자료 기간이 안 겹침),
    # area(비교 자료에 빠진 달). 구분이 없으면 None → agent는 missing_side.default(unknown) 순서
    side: str = None


@dataclass
class ExportCheck:
    """반출 검사 결과."""

    passed: bool
    reasons: list = field(default_factory=list)


@dataclass
class Period:
    """비교 기간. 각 구간은 (시작 연월, 끝 연월)."""

    prior: tuple
    recent: tuple


@dataclass
class ComparisonResult:
    """비교 결과 (docs/02 §2). status가 hold이면 수치 3개는 None."""

    status: str
    period: Period = None
    span_months: int = None
    my_change_pct: Decimal = None
    area_change_pct: Decimal = None
    gap_pp: Decimal = None
    hold_reasons: list = field(default_factory=list)
    limits: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    export_check: ExportCheck = None

    def to_dict(self):
        """화면·agent로 넘길 JSON 모양(docs/02 §2 예시와 같은 모양)으로 바꾼다."""

        def num(value):
            return None if value is None else float(value)

        return {
            "status": self.status,
            "period": None
            if self.period is None
            else {"recent": list(self.period.recent), "prior": list(self.period.prior)},
            "span_months": self.span_months,
            "my_change_pct": num(self.my_change_pct),
            "area_change_pct": num(self.area_change_pct),
            "gap_pp": num(self.gap_pp),
            "hold_reasons": [{"code": r.code, "fix": r.fix, "side": r.side} for r in self.hold_reasons],
            "limits": list(self.limits),
            "sources": list(self.sources),
            "export_check": None
            if self.export_check is None
            else {"passed": self.export_check.passed, "reasons": list(self.export_check.reasons)},
        }
