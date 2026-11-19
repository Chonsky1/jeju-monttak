"""G4. 다음 질문 고르기.

규칙: questions.json에서 물어야 하는 질문 중 order가 가장 작은 것.
외부 AI: 같은 후보 목록 안에서 질문 id를 고르고 말투만 다듬는다. 선택지는 항상 questions.json 것을 쓴다.
업종 확인(confirm)·업종 고르기(q_biz_pick)는 사전 매칭 결과에 따라 코드가 정하며 외부 AI를 부르지 않는다.
"""

from . import llm, report_text, slots, trace

TEXT_MAX = 80


def candidates(session):
    """지금 물을 수 있는 질문 id 목록(order 순)."""
    qs = slots.questions()
    out = [
        slots.QUESTION_OF[name]
        for name in slots.required_slots(session.slots)
        if session.slot_state.get(name) == slots.EMPTY
    ]
    return sorted(out, key=lambda qid: qs[qid]["order"])


def _step(session, config, question_id, text, made_by):
    from .session import Step

    q = slots.questions()[question_id]
    extra = q.get("extra_choice")
    session.current = question_id
    notice = session.pending.pop("miss_notice", None)  # 목록 밖 답으로 다시 묻는 경우에만 이유를 알린다
    return Step(
        kind="question",
        question_id=question_id,
        text=text,
        choices=slots.choices_for(question_id, config.sample_mode, session.pending.get("biz_candidates", ())),
        extra_choice={"label": extra["label"], "value": extra["value"]} if extra else None,
        allow_other=bool(q.get("allow_other")),
        made_by=made_by,
        help=slots.load("fallback/questions.json")["miss_help"] if notice == question_id else q.get("help"),
    )


def next_question(session, config):
    """다음 질문 Step. 물을 것이 없으면 None."""
    from .session import Step

    qs = slots.questions()
    pending = session.pending.get("biz_candidates") or []
    if len(pending) == 1:
        q = qs["q_biz"]
        session.current = "q_biz_confirm"
        trace.add(session, "clarify", question_id="q_biz_confirm", made_by="rule")
        return Step(
            kind="confirm",
            question_id="q_biz_confirm",
            text=q["confirm_text"].format(biz_nm=slots.biz_name(pending[0])),
            choices=list(q["confirm_choices"]),
            made_by="rule",
        )
    if len(pending) >= 2:
        trace.add(session, "clarify", question_id="q_biz_pick", made_by="rule")
        return _step(session, config, "q_biz_pick", qs["q_biz_pick"]["text"], "rule")

    cands = candidates(session)
    if not cands:
        return None
    chosen, text, made_by = cands[0], qs[cands[0]]["text"], "rule"

    answer = llm.ask_llm("clarify", session, config)
    if answer is not None:
        if answer.get("next_question_id") in cands:
            chosen, text, made_by = answer["next_question_id"], qs[answer["next_question_id"]]["text"], "llm"
            if report_text.safe_text(answer.get("text"), TEXT_MAX):
                keywords = qs[chosen].get("text_keywords")
                if keywords and not any(k in answer["text"] for k in keywords):
                    trace.add(session, "clarify", question_id=chosen, made_by="rule", fallback=True, violations=["off_topic"])  # 질문 핵심어가 없는 문장은 고정 문구로
                else:
                    text = answer["text"].strip()
        else:
            trace.add(session, "clarify", made_by="rule", fallback=True, violations=["not_in_candidates"])

    trace.add(session, "clarify", question_id=chosen, made_by=made_by)
    return _step(session, config, chosen, text, made_by)
