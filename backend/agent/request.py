"""G5-1. 외부 AI 요청 상자(AllowedRequest) 만들기.

출처 분리(v2, CaMeL): AllowedRequest는 AgentSession의 슬롯에서만 만든다. dict·문자열·엔진 결과를 받는 생성 경로가 없다.
이 모듈과 llm.py는 ComparisonResult·HoldReason·EngineError를 받는 함수를 두지 않는다.
"""

import json
from dataclasses import asdict, dataclass

from . import slots

TASKS = ("clarify", "plan")


@dataclass(frozen=True)
class AllowedRequest:
    task: str
    concern_type: str
    area: object  # str 또는 None
    biz_cd: object
    purpose: object
    owner_amount_kind: object
    changes: object
    missing_slots: tuple

    def to_json(self):
        data = asdict(self)
        data["missing_slots"] = list(self.missing_slots)
        return json.dumps(data, ensure_ascii=False, sort_keys=True)


def build(session, task):
    """AgentSession에서만 요청을 만든다. 다른 타입이면 TypeError."""
    from .session import AgentSession  # 순환 import 방지

    if not isinstance(session, AgentSession):
        raise TypeError("AllowedRequest는 AgentSession에서만 만든다")
    if task not in TASKS:
        raise ValueError("task는 clarify 또는 plan")

    def value(name):
        # hold 슬롯은 보내지 않는다(보류 사유가 외부 AI로 가지 않게)
        return session.slots.get(name) if session.slot_state.get(name) == slots.FILLED else None

    missing = tuple(n for n in slots.required_slots(session.slots) if session.slot_state.get(n) == slots.EMPTY)
    return AllowedRequest(
        task=task,
        concern_type=session.concern_type,
        area=value("area"),
        biz_cd=value("biz_cd"),
        purpose=value("purpose"),
        owner_amount_kind=value("owner_amount_kind"),
        changes=value("changes"),
        missing_slots=missing,
    )
