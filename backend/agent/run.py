"""G7. 계획 실행: check_answers → diagnose → 갈래.

- check_answers가 보류 사유를 내면 diagnose()를 부르지 않는다(SH-012 ①). 그 보류도 엔진과 같은
  ComparisonResult(status=hold)로 만들고 export_check()를 거친다(R01, A 조건).
- diagnose() 인자는 계획 args가 아니라 세션 슬롯에서 코드가 정한다. 외부 AI가 고른 계획이 인자를 바꿀 수 없다.
- 갈래 선택은 코드가 한다. 엔진 결과·보류 사유·오류는 외부 AI로 가지 않는다(이 모듈은 llm을 import하지 않는다).
"""

from ..engine.contracts import STATUS_HOLD, ComparisonResult, HoldReason
from ..engine.errors import EngineError
from ..engine.export_check import export_check
from ..engine.pipeline import area_trend, diagnose
from . import report_text, slots, trace

CHANGE_HOLD = ("opened", "closed_temp", "channel_change")
HOLD_CHANGE = "STATUS_OR_CHANNEL_CHANGE"
SOURCE_PUBLIC = ("hub_mashup", "bc_card")  # R7: 카드 저장은 공개 데이터 출처일 때만 (BC도 공개 데이터, 11/19)


def check_answers(session):
    """되물음 답에서 나오는 agent 보류 사유 [HoldReason]. 없으면 빈 목록."""
    rerun = slots.load("fallback/questions.json")["rerun"]
    codes = [session.hold_codes[n] for n in slots.SLOT_NAMES if n in session.hold_codes]
    if session.slots.get("changes") in CHANGE_HOLD:
        codes.append(HOLD_CHANGE)
    unique = list(dict.fromkeys(codes))
    return [HoldReason(code=c, fix=rerun[c]["text"]) for c in unique]


def _usable(candidate, actions, offered, area_and_biz):
    """후보를 지금 쓸 수 있는지. switch_source는 제안할 자료가 있을 때만(B4), 흐름 보기는 도구와 동네·업종이 있을 때만."""
    if candidate["action"] == "switch_source":
        return bool(offered)
    need = actions[candidate["action"]].get("requires_tool")
    if need and not (slots.tool_available(need) and area_and_biz):
        return False
    return True


def explain_hold(result, trend=False, offered=(), area_and_biz=True):
    """hold_reasons마다 사장님이 할 일 1개 {code, action, text, question_id} (데이터 보강 B4 일부).

    supplement.json의 후보 순서에서 지금 쓸 수 있는 첫 후보를 고른다(사유당 1개, 화면 모양 유지).
    빠진 쪽은 엔진이 준 reason.side(owner·period·area, SH-033)를 쓰고, 없으면 missing_side.default(unknown) 순서.
    고른 동작이 기존 기본 동작(questions.json rerun)과 같고 engine fix가 있으면 그 문장을 쓴다.
    쓸 수 있는 후보가 없는 사유는 안내를 내지 않는다. 안내가 하나도 없으면 session.run()이 최종 보류로 끝낸다.
    trend=True(동네 흐름만): 다시 올릴 파일이 없으므로 동네를 다시 고르게 한다(engine fix도 "다른 동네나 업종").
    """
    table = slots.load("fallback/supplement.json")
    rerun = slots.load("fallback/questions.json")["rerun"]
    default_side = table["missing_side"]["default"]
    guide = []
    for reason in result.hold_reasons:
        if trend:
            guide.append({"code": reason.code, "action": "reask", "text": reason.fix, "question_id": "q_area"})
            continue
        rule = table["rules"].get(reason.code)
        if rule is None:  # 표에 없는 코드: 지금까지처럼 다시 올리기
            guide.append({"code": reason.code, "action": "reupload", "text": reason.fix, "question_id": None})
            continue
        side = reason.side if reason.side in rule else default_side
        found = next((c for c in rule.get("any", rule.get(side, []))
                      if _usable(c, table["actions"], offered, area_and_biz)), None)
        if found is None:
            continue
        action = found["action"]
        default = rerun.get(reason.code, {})
        text = reason.fix if reason.fix and action == default.get("action") else found["text"]
        qid = found.get("question_id") or table["actions"][action]["rerun"].get("question_id")
        guide.append({"code": reason.code, "action": action, "text": text, "question_id": qid})
    return guide[: table["max_candidates"]]


def _result(kind, plan, session, **extra):
    from .session import AgentResult

    return AgentResult(kind=kind, plan_id=plan["plan_id"], plan_made_by=plan["made_by"], trace=session.trace, **extra)


def _finish_hold(result, plan, session, trend=False):
    result = export_check(result)
    trace.add(session, "tool", tool="explain_hold")
    # 제안할 자료 목록은 A의 candidates()가 생기면 보류마다 새로 채운다(B4 ③). 지금 쓰는 자료는 빼고 본다
    offered = [s for s in session.pending.get("switch_sources", []) if s != session.area_source]
    area_and_biz = bool(session.slots.get("area") and session.slots.get("biz_cd"))
    guide = explain_hold(result, trend, offered, area_and_biz)
    return _result("hold", plan, session, comparison=result.to_dict(), hold_guide=guide)


def _card_offer(result, session):
    # name은 화면용 이름이라 코드 필드 source로 본다(SH-014). source가 없으면 저장 제안 안 함
    offer = bool(result.sources) and all(s.get("source") in SOURCE_PUBLIC for s in result.sources)
    trace.add(session, "tool", tool="offer_card", skipped_reason=None if offer else "not_public_source")
    return offer


def _execute_trend(plan, session, area_csv_path, is_sample):
    """area_trend 계획: 사장님 자료 없이 동네·업종 흐름만(SH-012 ④, A의 area_trend)."""
    try:
        result = area_trend(
            area_csv_path, session.slots["area"], session.slots["biz_cd"],
            is_sample=is_sample, span=int(session.slots.get("span") or 3),
        )
    except EngineError as exc:
        trace.add(session, "tool", tool="area_trend", status="error", codes=[exc.code])
        return _result("error", plan, session, error_code=exc.code)
    trace.add(session, "tool", tool="area_trend", status=result.status)
    if result.status == STATUS_HOLD:
        return _finish_hold(result, plan, session, trend=True)

    names = [s["tool"] for s in plan["steps"]]
    sentences, card_offer = [], False
    if "make_trend_report" in names:
        sentences = report_text.render_trend(result)
        trace.add(session, "tool", tool="make_trend_report")
    if "offer_card" in names:
        card_offer = _card_offer(result, session)
    return _result("result", plan, session, comparison=result.to_dict(), sentences=sentences, card_offer=card_offer)


def execute(plan, session, owner_csv_path, area_csv_path, is_sample):
    """계획을 실행해 AgentResult를 돌려준다."""
    names = [s["tool"] for s in plan["steps"]]

    # 보류가 걸린 슬롯이 있으면 계획 모양과 상관없이 먼저 끝낸다(check_answers와 같은 판정).
    reasons = check_answers(session)
    if "check_answers" in names or reasons:
        trace.add(session, "tool", tool="check_answers", agent_hold_reasons=len(reasons))
    if reasons:
        return _finish_hold(ComparisonResult(status=STATUS_HOLD, hold_reasons=reasons), plan, session)

    if "area_trend" in names:
        return _execute_trend(plan, session, area_csv_path, is_sample)

    try:
        result = diagnose(
            owner_csv_path,
            area_csv_path,
            session.slots["area"],
            session.slots["biz_cd"],
            session.slots["owner_amount_kind"],
            is_sample=is_sample,
            span=int(session.slots.get("span") or 3),
        )
    except EngineError as exc:
        trace.add(session, "tool", tool="diagnose", status="error", codes=[exc.code])
        return _result("error", plan, session, error_code=exc.code, error_line=exc.line)
    trace.add(session, "tool", tool="diagnose", status=result.status)

    if result.status == STATUS_HOLD:
        return _finish_hold(result, plan, session)

    if session.slots.get("changes") == "unknown":
        result.limits.append(report_text.LIMIT_CHANGES_UNKNOWN)  # R17
    result = export_check(result)

    branch = next(s for s in plan["steps"] if s["tool"] == "diagnose").get("on", {}).get(result.status, [])
    sentences, card_offer = [], False
    for tool in branch:
        if tool == "make_report":
            sentences = report_text.render(result)
            trace.add(session, "tool", tool="make_report")
        elif tool == "offer_card":
            card_offer = _card_offer(result, session)
    return _result("result", plan, session, comparison=result.to_dict(), sentences=sentences, card_offer=card_offer)
