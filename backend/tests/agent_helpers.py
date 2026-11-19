"""agent 테스트 공용 도구: 샘플 경로, 가짜 어댑터, 끝까지 답하기.

외부 AI는 가짜 어댑터로 바꿔 끼운다. 실제 호출 테스트는 키가 있을 때만 수동으로 한다.
"""

import json
import urllib.error
from pathlib import Path

from backend.agent import session as S, slots
from backend.agent.config import AgentConfig

DATA = Path(__file__).resolve().parent.parent / "data"
OWNER_NORMAL = str(DATA / "sample_owner_normal.csv")
OWNER_MISSING_APR = str(DATA / "sample_owner_missing_apr.csv")
AREA = str(DATA / "sample_area_series.csv")

SECRET = "TEST_SECRET_7f3a"  # 밖으로 새면 안 되는 시험용 비공개 값

ANSWERS = {
    "q_area": "샘플동",
    "q_biz": "S00000",
    "q_purpose": "area_vs_me",
    "q_amount_kind": "card",
    "q_changes": "none",
}


class FakeAdapter:
    """받은 본문을 기록하고, 정해 둔 응답을 돌려준다. reply가 예외면 그 예외를 낸다."""

    def __init__(self, reply=None):
        self.reply = reply
        self.bodies = []
        self.requests = []  # 요청 JSON 부분만

    def __call__(self, prompt, req_json, schema, config):
        self.bodies.append(prompt + "\n\n" + req_json)
        self.requests.append(req_json)
        reply = self.reply(json.loads(req_json)) if callable(self.reply) else self.reply
        if isinstance(reply, BaseException):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)


def http_500():
    return urllib.error.HTTPError("https://example.invalid", 500, "error", None, None)


def config(adapter=None, **kw):
    if adapter is None:
        return AgentConfig(enabled=False, sample_mode=True, **kw)
    return AgentConfig(enabled=True, sample_mode=True, adapter=adapter, **kw)


def start_asking(concern_type, cfg):
    """샘플 모드는 동네·업종이 고정(FIX2)이라, 사전·보류 흐름 테스트용으로 두 슬롯을 비워 다시 묻게 한다."""
    s, step = S.start(concern_type, cfg)
    if step.kind == "unsupported":
        return s, step
    for slot in ("area", "biz_cd"):
        s.slots.pop(slot, None)
        s.slot_state[slot] = slots.EMPTY
    return s, S._next(s, cfg)


def answer_all(cfg, overrides=None):
    """questions 순서대로 끝까지 답한다. (session, 마지막 Step)."""
    answers = dict(ANSWERS, **(overrides or {}))
    s, step = start_asking("sales_drop", cfg)
    while step.kind == "question":
        s, step = S.answer(s, step.question_id, cfg, value=answers[step.question_id])
    return s, step
