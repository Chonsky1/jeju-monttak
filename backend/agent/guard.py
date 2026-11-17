"""G6. 외부 AI로 보내기 직전 검사(허용 목록 방식, BE-017).

결과 출력은 engine의 export_check()가, 외부 AI 요청은 이 check_outgoing()이 검사한다(R04, A 동의 11/17).
숫자를 일괄로 막지 않고 항목마다 허용 형식만 통과시킨다(업종코드에 숫자가 있음).
"""

import re
from dataclasses import fields

from . import slots
from .request import TASKS, AllowedRequest

TEST_SECRET_PREFIX = "TEST_SECRET_"  # 테스트에서 넣는 시험용 비공개 값의 접두어
BIZ_CD = re.compile(r"^[A-Z][0-9]{5}$")

FIELD_NAMES = ("task", "concern_type", "area", "biz_cd", "purpose", "owner_amount_kind", "changes", "missing_slots")
ENUMS = {
    "purpose": ("area_vs_me", "trend_only"),
    "owner_amount_kind": ("card", "total", "none"),
    "changes": ("none", "opened", "closed_temp", "channel_change", "unknown"),
}


class OutgoingBlocked(Exception):
    """보내면 안 되는 요청. item에는 걸린 항목 이름만 담는다(값은 담지 않는다)."""

    def __init__(self, item):
        self.item = item
        super().__init__(item)


def compose(prompt, req):
    """요청 본문 = 프롬프트 파일 + 요청 JSON. 이 둘 외에는 아무것도 붙이지 않는다."""
    return prompt + "\n\n" + req.to_json()


def check_outgoing(req, body, prompt):
    """통과하면 None, 아니면 OutgoingBlocked(항목 이름)."""
    if type(req) is not AllowedRequest:
        raise OutgoingBlocked("type")
    if tuple(f.name for f in fields(req)) != FIELD_NAMES:
        raise OutgoingBlocked("keys")
    if req.task not in TASKS:
        raise OutgoingBlocked("task")
    concern_values = {c["value"] for c in slots.load("schemas/slots.json")["concern_types"]}
    if req.concern_type not in concern_values:
        raise OutgoingBlocked("concern_type")
    for name, allowed in ENUMS.items():
        if getattr(req, name) is not None and getattr(req, name) not in allowed:
            raise OutgoingBlocked(name)
    if req.area is not None and req.area not in slots.area_names():
        raise OutgoingBlocked("area")
    if req.biz_cd is not None and not (
        isinstance(req.biz_cd, str) and BIZ_CD.match(req.biz_cd) and slots.biz_name(req.biz_cd)
    ):
        raise OutgoingBlocked("biz_cd")
    if not isinstance(req.missing_slots, tuple) or any(s not in slots.SLOT_NAMES for s in req.missing_slots):
        raise OutgoingBlocked("missing_slots")
    if body != compose(prompt, req):
        raise OutgoingBlocked("body")
    if TEST_SECRET_PREFIX in body:
        raise OutgoingBlocked("test_secret")
