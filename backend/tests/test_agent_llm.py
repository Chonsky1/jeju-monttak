"""외부 AI 호출·실패 대체·전송 경계 테스트 (G9). 가짜 어댑터만 쓴다."""

import json
import os
import tempfile
import unittest

from backend.agent import session as S
from backend.agent import slots
from backend.tests.agent_helpers import (
    start_asking,
    AREA, OWNER_MISSING_APR, OWNER_NORMAL, SECRET, FakeAdapter, answer_all, config, http_500,
)

GOOD_CLARIFY = {"next_question_id": "q_area", "text": "가게는 어느 동네에 있나요?", "made_by": "llm"}


def good_plan(req):
    p = json.loads(json.dumps(slots.load("fallback/plans.json")["plans"]["area_vs_me.card"]))
    p["why"], p["made_by"] = "카드 매출이라 같은 기준으로 비교할 수 있어요", "llm"
    return p


def router(clarify=None, plan=None):
    """task에 따라 다른 응답."""
    def reply(req):
        if req["task"] == "plan":
            return plan(req) if callable(plan) else plan
        if clarify is not None:
            return clarify
        first = req["missing_slots"][0]
        return {"next_question_id": slots.QUESTION_OF[first], "made_by": "llm"}
    return reply


class FallbackTest(unittest.TestCase):
    def run_all(self, cfg):
        s, step = answer_all(cfg)
        return S.run(s, OWNER_NORMAL, AREA, True, cfg)

    def test_failures_equal_rule_result(self):
        rule = self.run_all(config())
        for bad in (TimeoutError(), http_500(), "이건 JSON이 아님", "[1, 2]"):
            fake = FakeAdapter(bad)
            got = self.run_all(config(fake))
            self.assertTrue(fake.bodies)
            self.assertEqual((got.kind, got.plan_id, got.comparison, got.sentences),
                             (rule.kind, rule.plan_id, rule.comparison, rule.sentences))
            self.assertEqual(got.plan_made_by, "rule")

    def test_disabled_never_calls(self):
        fake = FakeAdapter(GOOD_CLARIFY)
        from backend.agent.config import AgentConfig
        cfg = AgentConfig(enabled=False, sample_mode=True, adapter=fake)
        answer_all(cfg)
        self.assertEqual(fake.bodies, [])

    def test_max_calls(self):
        fake = FakeAdapter(router(plan=good_plan))
        answer_all(config(fake, max_calls=2))
        self.assertEqual(len(fake.bodies), 2)

    def test_llm_plan_adopted(self):
        fake = FakeAdapter(router(plan=good_plan))
        s, step = answer_all(config(fake))
        self.assertEqual((step.made_by, step.why), ("llm", "카드 매출이라 같은 기준으로 비교할 수 있어요"))

    def test_llm_wrong_plan_falls_back(self):
        def wrong(req):
            p = good_plan(req)
            p["plan_id"], p["owner_amount_kind"] = "area_vs_me.total", "total"
            return p
        s, step = answer_all(config(FakeAdapter(router(plan=wrong))))
        self.assertEqual((step.made_by, s.plan["plan_id"]), ("rule", "area_vs_me.card"))

    def test_banned_text_replaced(self):
        fake = FakeAdapter(router(clarify={"next_question_id": "q_area", "text": "매출 하락 원인은 동네예요", "made_by": "llm"}))
        _, step = start_asking("sales_drop", config(fake))
        self.assertEqual((step.made_by, step.text), ("llm", slots.questions()["q_area"]["text"]))

    def test_question_outside_candidates_ignored(self):
        fake = FakeAdapter(router(clarify={"next_question_id": "q_changes", "made_by": "llm"}))
        _, step = start_asking("sales_drop", config(fake))
        self.assertEqual((step.question_id, step.made_by), ("q_area", "rule"))


class BoundaryTest(unittest.TestCase):
    """시험값을 기타 입력·파일명·EngineError 경로에 넣어도 가짜 어댑터가 받은 본문에 없다."""

    def test_secret_never_sent(self):
        fake = FakeAdapter(router(plan=good_plan))
        cfg = config(fake)
        s, step = start_asking("sales_drop", cfg)
        s, step = S.answer(s, "q_area", cfg, other_text=SECRET)  # 기타 입력
        s, step = S.answer(s, "q_area", cfg, other_text="샘플")
        while step.kind == "question":
            s, step = S.answer(s, step.question_id, cfg, value={
                "q_biz": "S00000", "q_purpose": "area_vs_me", "q_amount_kind": "card", "q_changes": "none"}[step.question_id])
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, SECRET + ".csv")  # 파일명
            with open(bad, "w", encoding="utf-8") as f:
                f.write("ym,amount\n202113,10\n")  # EngineError(BAD_YM) 경로
            result = S.run(s, bad, AREA, True, cfg)
        self.assertEqual(result.kind, "error")
        S.rerun(s, {"kind": "reask", "question_id": "q_changes"}, cfg)
        sent = "".join(fake.bodies)
        self.assertTrue(fake.bodies)
        self.assertNotIn(SECRET, sent)
        self.assertNotIn(SECRET, json.dumps(s.to_dict(), ensure_ascii=False))

    def test_no_result_backflow(self):
        """보류 → 재실행(reupload·reask) 전 과정에서 보류 코드·수치·limits 문구가 외부 AI로 가지 않는다."""
        fake = FakeAdapter(router(plan=good_plan))
        cfg = config(fake)
        s, _ = answer_all(cfg)
        held = S.run(s, OWNER_MISSING_APR, AREA, True, cfg)
        self.assertEqual(held.kind, "hold")
        S.rerun(s, {"kind": "reask", "question_id": "q_amount_kind"}, cfg)
        s, step = S.answer(s, "q_amount_kind", cfg, value="card")
        s, step = S.answer(s, "q_changes", cfg, value="none")
        done = S.rerun(s, {"kind": "reupload"}, cfg, OWNER_NORMAL, AREA, True)
        self.assertEqual(done.kind, "result")
        sent = "".join(fake.bodies)
        for leaked in ("INSUFFICIENT_COMMON_MONTHS", "샘플 기능 검증", "-10.0", "%p"):
            self.assertNotIn(leaked, sent)
        for req in fake.requests:  # 고정 프롬프트에는 도구 이름 explain_hold가 있으므로 요청 JSON만 본다
            self.assertNotIn("hold", req)

    def test_trace_has_no_values(self):
        fake = FakeAdapter(router(plan=good_plan))
        cfg = config(fake)
        s, _ = answer_all(cfg)
        S.run(s, OWNER_NORMAL, AREA, True, cfg)
        text = json.dumps(s.trace, ensure_ascii=False)
        for leaked in ("sample_owner", ".csv", "-10.0", "샘플동", SECRET):
            self.assertNotIn(leaked, text)


if __name__ == "__main__":
    unittest.main()
