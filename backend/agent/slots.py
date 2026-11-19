"""슬롯 정의·선택지·사전 매칭(G2, G3-1)과 형식 파일 읽기.

agent는 파일을 쓰지 않는다. schemas/·fallback/·dictionaries/·prompts/를 읽기만 한다.
기타 입력(other_text)은 match()에서 사전과 비교만 하고, 이 모듈은 그 글자를 어디에도 저장하지 않는다.
"""

import json
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent

EMPTY, FILLED, HOLD = "empty", "filled", "hold"
SLOT_NAMES = ("area", "biz_cd", "purpose", "span", "owner_amount_kind", "changes")

# 슬롯 → 묻는 질문 id
QUESTION_OF = {
    "area": "q_area",
    "biz_cd": "q_biz",
    "purpose": "q_purpose",
    "span": "q_span",
    "owner_amount_kind": "q_amount_kind",
    "changes": "q_changes",
}
# 다시 물을 때 함께 비울 딸린 슬롯(R11: 답을 고치면 그 질문과 딸린 질문만)
DEPENDENTS = {
    "area": (),
    "biz_cd": (),
    "purpose": ("owner_amount_kind", "changes"),
    "span": (),
    "owner_amount_kind": ("changes",),
    "changes": (),
}


@lru_cache(maxsize=None)
def load(relpath):
    """agent 폴더 안의 JSON 파일을 읽는다(읽기 전용, 결과는 바꾸지 말 것)."""
    with open(HERE / relpath, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=None)
def load_text(relpath):
    return (HERE / relpath).read_text(encoding="utf-8")


def questions():
    return {q["id"]: q for q in load("fallback/questions.json")["questions"]}


def tool_available(name):
    return any(t["name"] == name and t.get("available", True) for t in load("fallback/tools.json")["tools"])


def areas(sample_mode):
    return [a for a in load("dictionaries/areas.json")["areas"] if sample_mode or not a.get("sample_only")]


def bizs(sample_mode):
    return [b for b in load("dictionaries/biz.json")["biz"] if sample_mode or not b.get("sample_only")]


def area_names():
    return {a["name"] for a in load("dictionaries/areas.json")["areas"]}


def biz_name(biz_cd):
    return next((b["biz_nm"] for b in load("dictionaries/biz.json")["biz"] if b["biz_cd"] == biz_cd), None)


def _norm(text):
    return "".join(text.split()).lower()


def match(kind, text, sample_mode=False):
    """G3-1. 공백 제거·소문자로 이름·별칭과 비교해 후보 값 목록을 돌려준다. 확정하지 않는다.

    kind: 'area'면 동네 이름 목록, 'biz'면 업종코드 목록.
    """
    key = _norm(text or "")
    if not key:
        return []
    if kind == "area":
        rows, value_key, name_key = areas(sample_mode), "name", "name"
    elif kind == "biz":
        rows, value_key, name_key = bizs(sample_mode), "biz_cd", "biz_nm"
    else:
        raise ValueError("kind는 area 또는 biz")
    found = []
    for row in rows:
        names = [row[name_key], *row.get("aliases", [])]
        if any(_norm(n) == key for n in names) and row[value_key] not in found:
            found.append(row[value_key])
    return found


def choices_for(question_id, sample_mode, biz_candidates=()):
    """화면에 보여 줄 선택지 [{label, value}]. 쓸 수 없는 도구가 필요한 선택지는 숨긴다(R11)."""
    q = questions()[question_id]
    if question_id == "q_area":
        return [{"label": a["name"].split(" ", 1)[-1], "value": a["name"], "group": a["city"]} for a in areas(sample_mode)]
    if question_id == "q_biz":
        return [{"label": b["biz_nm"], "value": b["biz_cd"], "group": b["group"]} for b in bizs(sample_mode)]
    if question_id == "q_biz_pick":
        return [{"label": biz_name(c), "value": c} for c in biz_candidates]
    return [
        {"label": c["label"], "value": c["value"]}
        for c in q.get("choices", [])
        if not c.get("requires_tool") or tool_available(c["requires_tool"])
    ]


def label_of(question_id, value):
    """고른 값의 화면 글자(answers 목록용). 사전·선택지에 있는 글자만 돌려준다."""
    q = questions()[question_id]
    extra = q.get("extra_choice")
    if extra and value == extra["value"]:
        return extra["label"]
    if question_id in ("q_biz", "q_biz_pick"):
        return biz_name(value)
    if question_id == "q_area":
        return value if value in area_names() else None
    return next((c["label"] for c in q.get("choices", []) if c["value"] == value), None)


def required_slots(slots):
    """지금 답 기준으로 채워야 하는 슬롯(slots.json의 required / required_if)."""
    needed = ["area", "biz_cd", "purpose"]
    if slots.get("purpose"):
        needed.append("span")
    if slots.get("purpose") == "area_vs_me":
        needed.append("owner_amount_kind")
        if slots.get("owner_amount_kind") in ("card", "total"):
            needed.append("changes")
    return needed
