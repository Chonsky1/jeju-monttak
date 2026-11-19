"""web이 부르는 입구 4개: start · answer · run · rerun (G1~G3).

agent는 상태를 메모리에 들고 있지 않는다. AgentSession을 to_dict()로 web에 돌려주고,
web이 runs/<run_id>/session.json에 두었다가 from_dict()로 다시 넘긴다(삭제 대상이 실행 폴더 하나로 모임).
세션에는 슬롯 값(선택지·사전 값)만 남는다. 매출·고민 원문·기타 입력 원문은 남기지 않는다.
"""

import uuid
from dataclasses import asdict, dataclass, field

from . import clarify, plan as plan_mod, report_text, run as run_mod, slots, trace

MAX_RERUNS = slots.load("fallback/supplement.json")["max_reruns"]  # 보류 뒤 재판정 상한(B5). 질문 반복 상한(max_asks)과 별개


@dataclass
class AgentSession:
    run_id: str
    concern_type: str
    slots: dict = field(default_factory=dict)
    slot_state: dict = field(default_factory=lambda: {n: slots.EMPTY for n in slots.SLOT_NAMES})
    hold_codes: dict = field(default_factory=dict)  # 슬롯 → agent 보류 코드
    asked: list = field(default_factory=list)  # 답을 받은 질문 id(순서대로)
    misses: dict = field(default_factory=dict)  # 질문 id → 맞지 않은 기타 입력 횟수
    pending: dict = field(default_factory=dict)  # biz_candidates: 사전 매칭 후보 업종코드, switch_sources: 바꿀 수 있는 비교 자료 코드(B4가 채움)
    current: object = None  # 지금 화면에 나간 질문 id
    plan: object = None
    llm_calls: int = 0
    ai_mode: str = "off"  # "on"이면 외부 AI 사용 설정, "off"면 규칙 기반(R18 안내 문구용)
    area_source: object = None  # switch_source로 고른 비교 자료 코드(등록표 source). None이면 web 기본 자료
    holds: int = 0  # 이 세션에서 나온 보류 결과 수(데이터 보강 B5). 첫 보류 + 재판정 MAX_RERUNS번까지
    trace: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


@dataclass
class Step:
    kind: str  # question | confirm | ready | unsupported
    question_id: object = None
    text: str = ""
    choices: list = field(default_factory=list)  # [{label, value}]
    extra_choice: object = None  # {label, value} 또는 None
    allow_other: bool = False
    made_by: str = "rule"
    help: object = None
    plan_summary: object = None  # ready: [str]
    why: object = None  # ready: str
    answers: object = None  # ready: [{question_id, question, label}]
    hold_now: bool = False  # ready: 보류가 이미 정해져 파일 올리기 없이 바로 run을 부른다(SH-023)

    def to_dict(self):
        return asdict(self)


@dataclass
class AgentResult:
    kind: str  # result | hold | error
    plan_id: object = None
    plan_made_by: object = None
    comparison: object = None  # ComparisonResult.to_dict() (hold일 때도 같은 모양)
    sentences: list = field(default_factory=list)
    hold_guide: list = field(default_factory=list)  # [{code, action, text, question_id}]
    card_offer: bool = False
    error_code: object = None
    error_line: object = None  # 파일 오류가 난 줄 번호(EngineError.line). 없으면 None
    reruns_left: object = None  # 보류 뒤 남은 재판정 횟수(B5). 0인 보류는 최종 보류이고 hold_guide가 비어 있다
    trace: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def _supported(concern_type):
    return any(
        c["value"] == concern_type and c.get("supported")
        for c in slots.load("schemas/slots.json")["concern_types"]
    )


def _all_answered(session):
    if session.pending.get("biz_candidates"):
        return False
    return all(session.slot_state[n] != slots.EMPTY for n in slots.required_slots(session.slots))


def _answers(session):
    qs = slots.questions()
    out = []
    for qid in session.asked:
        slot = qs[qid]["slot"]
        if session.slot_state.get(slot) == slots.HOLD:
            label = qs[qid]["extra_choice"]["label"]
        else:
            label = slots.label_of(qid, session.slots.get(slot))
        out.append({"question_id": qid, "question": qs[qid]["text"], "label": label})
    return out


# 보류가 이미 정해졌을 때 쓰는 계획. 슬롯이 비어 있어 결정표를 못 타도 run()이 보류 안내를 낸다(SH-023)
HOLD_PLAN = {
    "plan_id": "hold_now",
    "made_by": "rule",
    "steps": [{"tool": "check_answers"}],
    "why": "고른 답만으로 지금은 같은 기준으로 비교하기 어려워요. 파일 없이 바로 안내해 드릴게요.",
}


def _hold_now(session):
    return bool(session.hold_codes) or session.slots.get("changes") in run_mod.CHANGE_HOLD


def _next(session, config):
    """다음 질문 Step, 또는 다 찼으면 계획을 고른 뒤 ready Step. 보류가 정해졌으면 질문 없이 바로 ready(hold_now)."""
    if _hold_now(session):
        session.current = None
        session.plan = dict(HOLD_PLAN)
        trace.add(session, "plan", plan_id="hold_now", made_by="rule", validated=True)
        return Step(
            kind="ready",
            text="이렇게 이해했어요.",
            made_by="rule",
            plan_summary=[plan_mod.STEP_TEXT["check_answers"]],
            why=HOLD_PLAN["why"],
            answers=_answers(session),
            hold_now=True,
        )
    step = clarify.next_question(session, config) if not _all_answered(session) else None
    if step is not None:
        return step
    session.current = None
    chosen = plan_mod.choose_plan(session, config)
    if chosen is None:
        text = slots.load("fallback/questions.json")["unsupported_no_data"]["text"]
        return Step(kind="unsupported", text=text)
    session.plan = chosen
    return Step(
        kind="ready",
        text="이렇게 이해했어요. 아래 순서로 진단할게요.",
        made_by=chosen["made_by"],
        plan_summary=plan_mod.summary(chosen),
        why=chosen["why"],
        answers=_answers(session),
    )


def start(concern_type, config, run_id=None):
    """G1. 새 세션과 첫 Step."""
    session = AgentSession(run_id=run_id or uuid.uuid4().hex, concern_type=concern_type)
    session.ai_mode = "on" if config.ai_on else "off"
    if not _supported(concern_type):
        trace.add(session, "start", status="unsupported")
        text = slots.load("fallback/questions.json")["unsupported_concern"]["text"]
        return session, Step(kind="unsupported", text=text)
    trace.add(session, "start", status="ok")
    if config.sample_mode:  # 샘플은 샘플동·샘플업종·비교 기간 3개월 고정이라 묻지 않는다
        for slot, value in (("area", "샘플동"), ("biz_cd", "S00000"), ("span", "3")):
            session.slots[slot] = value
            session.slot_state[slot] = slots.FILLED
    return session, _next(session, config)


def _mark_asked(session, qid):
    if qid not in session.asked:
        session.asked.append(qid)


def _fill(session, slot, value, qid):
    session.slots[slot] = value
    session.slot_state[slot] = slots.FILLED
    session.hold_codes.pop(slot, None)
    _mark_asked(session, qid)


def _hold(session, slot, code, qid):
    session.slots[slot] = None
    session.slot_state[slot] = slots.HOLD
    session.hold_codes[slot] = code
    session.pending.pop("biz_candidates", None)
    _mark_asked(session, qid)


def _miss(session, qid, slot):
    """맞는 값이 없을 때. 같은 질문 최대 2번(max_asks), 넘으면 extra_choice와 같게 hold."""
    session.misses[qid] = session.misses.get(qid, 0) + 1
    max_asks = slots.load("fallback/questions.json")["max_asks"]
    if session.misses[qid] >= max_asks:
        extra = slots.questions()[qid]["extra_choice"]
        _hold(session, slot, extra["sets_agent_hold"], qid)
    else:
        session.pending["miss_notice"] = qid  # 다시 묻는 질문의 help에 안내 문구를 한 번 붙인다(clarify._step이 지움)


def answer(session, question_id, config, value=None, other_text=None):
    """G2. 선택지 값(value) 또는 기타 입력(other_text) 하나를 받는다. 형식이 틀리면 ValueError.

    other_text는 사전 매칭에만 쓰고 이 함수가 끝나면 버린다. 세션·trace·외부 AI 어디에도 남기지 않는다.
    """
    if session.current is None or question_id != session.current:
        raise ValueError("지금 묻는 질문이 아님")
    if (value is None) == (other_text is None):
        raise ValueError("value와 other_text 중 하나만")

    qs = slots.questions()
    if question_id == "q_biz_confirm":
        candidate = session.pending["biz_candidates"][0]
        if value == "yes":
            session.pending.pop("biz_candidates")
            _fill(session, "biz_cd", candidate, "q_biz")
        elif value == "no":
            session.pending.pop("biz_candidates")
            _miss(session, "q_biz", "biz_cd")
        else:
            raise ValueError("yes 또는 no")
        return session, _next(session, config)

    q = qs[question_id]
    slot = q["slot"]
    extra = q.get("extra_choice")

    if value is not None:
        if extra and value == extra["value"]:
            _hold(session, slot, extra["sets_agent_hold"], question_id)
        elif value in {c["value"] for c in slots.choices_for(
                question_id, config.sample_mode, session.pending.get("biz_candidates", ()))}:
            session.pending.pop("biz_candidates", None)
            _fill(session, slot, value, question_id)
        else:
            raise ValueError("선택지에 없는 값")
        return session, _next(session, config)

    if question_id not in ("q_area", "q_biz"):  # 화면은 직접 입력 칸을 그리지 않는다(allow_other 거짓, 11/19). 서버 사전 매칭 경로만 남겨 둠
        raise ValueError("기타 입력을 받지 않는 질문")
    found = slots.match("area" if slot == "area" else "biz", other_text, config.sample_mode)
    other_text = None  # 매칭 뒤 버린다
    if slot == "area" and len(found) == 1:
        _fill(session, "area", found[0], question_id)
    elif slot == "biz_cd" and found:
        session.pending["biz_candidates"] = found  # 1개면 확인, 2개 이상이면 q_biz_pick
        _mark_asked(session, question_id)
    else:
        _miss(session, question_id, slot)
    return session, _next(session, config)


def run(session, owner_csv_path, area_csv_path, is_sample, config):
    """G3. 계획 실행. web이 정한 실행 폴더 안 경로를 받는다. session은 trace가 늘어난 채로 web이 다시 저장한다."""
    if session.plan is None:
        raise ValueError("계획이 없음. 질문을 먼저 끝내야 함")
    if session.holds > MAX_RERUNS:
        raise ValueError("재판정 상한을 넘음. 최종 보류로 끝난 세션")
    result = run_mod.execute(session.plan, session, owner_csv_path, area_csv_path, is_sample)
    if result.kind != "hold":
        return result
    session.holds += 1
    if not result.hold_guide:  # 쓸 수 있는 보강 후보가 없음(B4): 남은 횟수와 상관없이 최종 보류
        session.holds = MAX_RERUNS + 1
    result.reruns_left = MAX_RERUNS + 1 - session.holds
    if result.reruns_left == 0:
        result.hold_guide = []  # 최종 보류: 더 제안하지 않는다
        result.sentences = report_text.final_hold(result.comparison["hold_reasons"])  # {code, side}: 원인별 문장(SH-033)
        trace.add(session, "final_hold")
    return result


def rerun(session, change, config, owner_csv_path=None, area_csv_path=None, is_sample=False):
    """G3 재실행(SH-003 기본안, R11).

    {"kind": "reupload"}: 답은 그대로 두고 diagnose()부터 → AgentResult
    {"kind": "reask", "question_id": ...}: 그 질문과 딸린 질문을 비우고 계획을 초기화 → 다음 Step
    {"kind": "switch_source", "source": ...}: 답은 그대로 두고 비교 자료만 바꿔 진단부터 → AgentResult
    진단 전 "고칠래요"도 reask를 쓴다.

    switch_source(데이터 보강 B2): source는 보류 안내에서 제안한 코드(session.pending["switch_sources"])만 받는다.
    source → 파일 경로는 web이 등록표로 정해 area_csv_path로 넘긴다(agent는 파일 위치를 고르지 않는다).
    """
    if session.holds > MAX_RERUNS:
        raise ValueError("재판정 상한을 넘음. 최종 보류로 끝난 세션")  # B5: 상태를 바꾸기 전에 막는다
    kind = change.get("kind")
    if kind == "reupload":
        trace.add(session, "rerun", change="reupload")
        return run(session, owner_csv_path, area_csv_path, is_sample, config)
    if kind == "switch_source":
        source = change.get("source")
        if source not in session.pending.get("switch_sources", []):
            raise ValueError("보류 안내에서 제안하지 않은 비교 자료")
        if source == session.area_source:
            raise ValueError("지금 쓰는 비교 자료와 같음")  # 같은 자료로 다시 돌리면 같은 보류가 나고 재판정 횟수만 준다
        if area_csv_path is None:
            raise ValueError("switch_source에는 web이 고른 비교 자료 경로가 필요")
        session.area_source = source
        trace.add(session, "rerun", change="switch_source", source=source)
        return run(session, owner_csv_path, area_csv_path, is_sample, config)
    if kind != "reask":
        raise ValueError("change.kind는 reupload, reask, switch_source 중 하나")

    qid = "q_biz" if change.get("question_id") == "q_biz_pick" else change.get("question_id")
    if qid not in slots.QUESTION_OF.values():
        raise ValueError("다시 물을 수 없는 질문")
    slot = slots.questions()[qid]["slot"]
    for name in (slot, *slots.DEPENDENTS[slot]):
        session.slots.pop(name, None)
        session.slot_state[name] = slots.EMPTY
        session.hold_codes.pop(name, None)
        session.misses.pop(slots.QUESTION_OF[name], None)
        session.asked = [a for a in session.asked if a != slots.QUESTION_OF[name]]
    if slot == "biz_cd":
        session.pending.pop("biz_candidates", None)
        session.misses.pop("q_biz_pick", None)
    session.plan = None
    trace.add(session, "rerun", change="reask", question_id=qid)
    return session, _next(session, config)
