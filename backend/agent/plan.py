"""G5. 계획 고르기·검증.

규칙: plans.json 결정표에서 슬롯으로 계획 이름을 찾고 기본 계획을 쓴다.
외부 AI: plan.schema.json 모양의 응답이 스키마 + 순서 규칙(R1~R11)을 모두 통과할 때만 채택한다.
R2(계획 이름 = 결정표 결과) 때문에 외부 AI가 바꿀 수 있는 것은 사실상 why 문장과 갈래 안 도구 선택이다(4부 안 A).
"""

import copy
import re

from . import llm, report_text, slots, trace

WHY_MAX = 120
MAX_STEPS = 6
ARG_VALUE = re.compile(r"^(\$[a-z_]+|card|total|true|false)$")
BRANCH_TOOLS = {
    "comparable": {"make_report", "offer_card"},
    "reference_only": {"make_report", "offer_card"},
    "hold": {"explain_hold"},
}
TOP_KEYS = {"plan_id", "purpose", "owner_amount_kind", "steps", "why", "made_by"}

# 진단 전 계획 요약(화면용 고정 문구). 금지 표현을 쓰지 않는다.
STEP_TEXT = {
    "check_answers": "답해 주신 동네·업종·가게 변화를 먼저 확인해요.",
    "diagnose": "올려 주신 매출과 같은 동네·업종 카드 이용액을 최근 3개월과 직전 3개월로 나눠 비교해요.",
    "area_trend": "같은 동네·업종의 카드 이용액 흐름을 계산해요.",
    "make_trend_report": "동네·업종 흐름을 쉬운 문장으로 정리해요.",
    "offer_card": "공개 데이터 결과라면 동네 카드로 저장할지 여쭤봐요.",
}
BRANCH_TEXT = "비교할 수 있으면 결과와 한계를 정리하고, 비교할 수 없으면 고칠 방법을 알려 드려요."


def _plans():
    return slots.load("fallback/plans.json")


def _tools():
    return {t["name"]: t for t in slots.load("fallback/tools.json")["tools"]}


def decide(slot_values):
    """결정표에서 계획 이름을 찾는다. 없으면 None."""
    for row in _plans()["decision_table"]:
        if row["purpose"] != slot_values.get("purpose"):
            continue
        if row["owner_amount_kind"] in ("*", slot_values.get("owner_amount_kind")):
            return row["plan_id"]
    return None


def plan_tools(plan):
    names = []
    for step in plan["steps"]:
        names.append(step["tool"])
        for branch in step.get("on", {}).values():
            names.extend(branch)
    return names


def usable(plan_id):
    """그 계획이 쓰는 도구가 모두 available인지(R11)."""
    tools = _tools()
    plan = _plans()["plans"][plan_id]
    return all(tools.get(n, {}).get("available", False) for n in plan_tools(plan))


def _schema_violations(p):
    v = []
    if not isinstance(p, dict) or set(p) != TOP_KEYS:
        return ["schema_keys"]
    if p["plan_id"] not in _plans()["plans"]:
        v.append("schema_plan_id")
    if p["purpose"] not in ("area_vs_me", "trend_only"):
        v.append("schema_purpose")
    if p["owner_amount_kind"] not in ("card", "total", "none"):
        v.append("schema_kind")
    if p["made_by"] not in ("llm", "rule"):
        v.append("schema_made_by")
    if not report_text.safe_text(p["why"], WHY_MAX):
        v.append("schema_why")
    steps = p["steps"]
    if not isinstance(steps, list) or not steps:
        return v + ["schema_steps"]
    for s in steps:
        if not isinstance(s, dict) or "tool" not in s or set(s) - {"tool", "args", "on"}:
            return v + ["schema_step"]
        if not isinstance(s.get("args", {}), dict) or not isinstance(s.get("on", {}), dict):
            return v + ["schema_step"]
        on = s.get("on", {})
        if set(on) - set(BRANCH_TOOLS) or any(
            not isinstance(items, list) or not all(isinstance(i, str) for i in items) for items in on.values()
        ):
            v.append("schema_on")
    return v


def validate(plan_dict, session):
    """(ok, violations). violations는 어긴 규칙 이름 목록(trace에 남김)."""
    v = _schema_violations(plan_dict)
    if v:
        return False, v
    p, tools = plan_dict, _tools()
    steps = p["steps"]
    names = [s["tool"] for s in steps]

    if any(n not in tools for n in plan_tools(p)):
        v.append("R1")
    expected = decide(session.slots)
    rule_plan = _plans()["plans"].get(expected) if expected else None
    if (
        rule_plan is None
        or p["plan_id"] != expected
        or p["purpose"] != rule_plan["purpose"]
        or p["owner_amount_kind"] != rule_plan["owner_amount_kind"]
    ):
        v.append("R2")
    if "diagnose" in names and "check_answers" not in names[: names.index("diagnose")]:
        v.append("R3")
    if any(s.get("on") and s["tool"] != "diagnose" for s in steps):
        v.append("R4")
    if "make_report" in names or (
        "make_trend_report" in names
        and ("area_trend" not in names or names.index("area_trend") > names.index("make_trend_report"))
    ):
        v.append("R5")
    for s in steps:
        for branch, items in s.get("on", {}).items():
            if not set(items) <= BRANCH_TOOLS[branch]:
                v.append("R6" if "offer_card" in items and branch == "hold" else "R5")
    if p["owner_amount_kind"] == "none" and "diagnose" in names:
        v.append("R8")
    if any(not isinstance(a, str) or not ARG_VALUE.match(a) for s in steps for a in s.get("args", {}).values()):
        v.append("R9")
    if len(steps) > MAX_STEPS:
        v.append("R10")
    if any(not tools.get(n, {}).get("available", False) for n in plan_tools(p)):
        v.append("R11")
    return not v, sorted(set(v))


def choose_plan(session, config):
    """계획 dict. 쓸 수 있는 계획이 없으면 None."""
    plan_id = decide(session.slots)
    if plan_id is None or not usable(plan_id):
        trace.add(session, "plan", plan_id=plan_id, made_by="rule", validated=False, violations=["R11"])
        return None
    rule_plan = copy.deepcopy(_plans()["plans"][plan_id])

    answer = llm.ask_llm("plan", session, config)
    if answer is not None:
        ok, violations = validate(answer, session)
        if ok:
            chosen = copy.deepcopy(answer)
            chosen["made_by"] = "llm"
            trace.add(session, "plan", plan_id=plan_id, made_by="llm", validated=True)
            return chosen
        trace.add(session, "plan", plan_id=plan_id, made_by="rule", validated=False,
                  violations=violations, fallback=True)
        return rule_plan

    trace.add(session, "plan", plan_id=plan_id, made_by="rule", validated=True)
    return rule_plan


def summary(plan):
    """진단 전 계획 요약(문자열 배열, 한 줄씩)."""
    lines = [STEP_TEXT[s["tool"]] for s in plan["steps"] if s["tool"] in STEP_TEXT]
    if any(s.get("on") for s in plan["steps"]):
        lines.append(BRANCH_TEXT)
    return lines
