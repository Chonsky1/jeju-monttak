"""agent 끝까지 흐름 테스트 (G1~G3, G7, G8). 외부 AI 꺼짐(규칙 기반)."""

import json
import unittest
from pathlib import Path
from unittest import mock

from backend.agent import report_text, run
from backend.engine.contracts import ComparisonResult
from backend.agent import session as S
from backend.tests.agent_helpers import AREA, OWNER_MISSING_APR, OWNER_NORMAL, answer_all, config, start_asking


class CardOfferTest(unittest.TestCase):
    def test_public_sources_get_offer(self):
        """R7: 공개 데이터(허브 매쉬업·BC카드) 결과만 동네 카드 저장을 제안한다. 샘플은 제안하지 않는다."""
        s, _ = answer_all(config())
        for source, offer in (("hub_mashup", True), ("bc_card", True), ("sample", False)):
            with self.subTest(source=source):
                result = ComparisonResult(status="comparable", sources=[{"name": "x", "source": source}])
                self.assertEqual(run._card_offer(result, s), offer)


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.cfg = config()

    def test_example1_card_comparable(self):
        s, step = answer_all(self.cfg)
        self.assertEqual(step.kind, "ready")
        r = S.run(s, OWNER_NORMAL, AREA, True, self.cfg)
        self.assertEqual((r.kind, r.plan_id, r.comparison["status"]), ("result", "area_vs_me.card", "comparable"))
        self.assertIn("최근 3개월(내 가게) -10.0%, 같은 동네·업종 +5.0%, 차이 -15.0%p", r.sentences)
        self.assertFalse(r.card_offer)  # 샘플 출처 → R7

    def test_example2_total_reference_only(self):
        s, _ = answer_all(self.cfg, {"q_amount_kind": "total"})
        r = S.run(s, OWNER_NORMAL, AREA, True, self.cfg)
        self.assertEqual((r.plan_id, r.comparison["status"]), ("area_vs_me.total", "reference_only"))
        self.assertEqual(r.sentences[0], report_text.REFERENCE_FIRST)

    def test_rerun_after_missing_month(self):
        s, _ = answer_all(self.cfg)
        held = S.run(s, OWNER_MISSING_APR, AREA, True, self.cfg)
        self.assertEqual(held.kind, "hold")
        self.assertEqual(held.hold_guide[0]["code"], "INSUFFICIENT_COMMON_MONTHS")
        self.assertEqual(held.hold_guide[0]["action"], "reupload")
        slots_before = dict(s.slots)
        r = S.rerun(s, {"kind": "reupload"}, self.cfg, OWNER_NORMAL, AREA, True)
        self.assertEqual(r.kind, "result")
        self.assertEqual(s.slots, slots_before)  # R11: 재업로드는 답을 그대로 둔다

    def test_agent_hold_skips_diagnose(self):
        s, _ = answer_all(self.cfg, {"q_changes": "opened"})
        with mock.patch.object(run, "diagnose") as called:
            r = S.run(s, OWNER_NORMAL, AREA, True, self.cfg)
        called.assert_not_called()
        self.assertEqual(r.kind, "hold")
        # R01: 엔진 보류와 같은 모양 + export_check 거침
        self.assertEqual(r.comparison["status"], "hold")
        self.assertEqual(r.comparison["hold_reasons"][0]["code"], "STATUS_OR_CHANNEL_CHANGE")
        self.assertTrue(r.comparison["export_check"]["passed"])
        self.assertIsNone(r.comparison["my_change_pct"])
        # area_trend가 있으면 흐름 보기 제안(q_purpose로 돌아가 '흐름만'), 없으면 후보 없음 → 안내 없음(B4: 최종 보류)
        self.assertEqual((r.hold_guide[0]["action"], r.hold_guide[0]["question_id"]), ("suggest_trend_only", "q_purpose"))
        with mock.patch("backend.agent.slots.tool_available", lambda name: name != "area_trend"):
            held = ComparisonResult(status="hold", hold_reasons=run.check_answers(s))
            self.assertEqual(run.explain_hold(held), [])

    def test_extra_choice_hold_goes_to_reask(self):
        cfg = self.cfg
        s, step = start_asking("sales_drop", cfg)
        s, step = S.answer(s, "q_area", cfg, value="not_listed")
        self.assertEqual((step.kind, step.hold_now), ("ready", True))  # SH-023: 남은 질문 없이 바로 보류 안내
        self.assertIn({"question_id": "q_area", "question": "가게가 어느 동네에 있나요?", "label": "목록에 없어요"},
                      step.answers)
        r = S.run(s, OWNER_NORMAL, AREA, True, cfg)
        self.assertEqual(r.hold_guide[0], {"code": "AREA_BOUNDARY_MISMATCH", "action": "reask",
                                           "text": r.hold_guide[0]["text"], "question_id": "q_area"})
        s, step = S.rerun(s, {"kind": "reask", "question_id": "q_area"}, cfg)
        self.assertEqual(step.question_id, "q_area")
        s, step = S.answer(s, "q_area", cfg, value="샘플동")
        while step.kind == "question":
            s, step = S.answer(s, step.question_id, cfg, value={
                "q_biz": "S00000", "q_purpose": "area_vs_me", "q_amount_kind": "card", "q_changes": "none"}[step.question_id])
        self.assertEqual((step.kind, step.hold_now), ("ready", False))
        self.assertEqual(S.run(s, OWNER_NORMAL, AREA, True, cfg).kind, "result")

    def test_reask_clears_dependents(self):
        s, _ = answer_all(self.cfg)
        s, step = S.rerun(s, {"kind": "reask", "question_id": "q_purpose"}, self.cfg)
        self.assertEqual(step.question_id, "q_purpose")
        self.assertNotIn("owner_amount_kind", s.slots)
        self.assertNotIn("changes", s.slots)
        self.assertIsNone(s.plan)
        self.assertEqual(s.slots["area"], "샘플동")

    def test_changes_unknown_adds_limit(self):
        s, _ = answer_all(self.cfg, {"q_changes": "unknown"})
        r = S.run(s, OWNER_NORMAL, AREA, True, self.cfg)
        self.assertIn(report_text.LIMIT_CHANGES_UNKNOWN, r.comparison["limits"])

    def test_ready_step_format(self):
        _, step = answer_all(self.cfg)
        d = step.to_dict()
        self.assertTrue(all(isinstance(x, str) for x in d["plan_summary"]))
        self.assertEqual([a["question_id"] for a in d["answers"]],
                         ["q_area", "q_biz", "q_purpose", "q_amount_kind", "q_changes"])
        self.assertTrue(all(set(a) == {"question_id", "question", "label"} for a in d["answers"]))

    def test_session_roundtrip_json(self):
        s, _ = answer_all(self.cfg)
        again = S.AgentSession.from_dict(json.loads(json.dumps(s.to_dict(), ensure_ascii=False)))
        self.assertEqual(S.run(again, OWNER_NORMAL, AREA, True, self.cfg).kind, "result")

    def test_sentences_have_no_banned_phrases(self):
        for kind in ("card", "total"):
            s, _ = answer_all(self.cfg, {"q_amount_kind": kind})
            for line in S.run(s, OWNER_NORMAL, AREA, True, self.cfg).sentences:
                self.assertFalse(report_text.has_banned(line), line)

    def test_ai_mode_reflects_config(self):
        s, _ = start_asking("sales_drop", self.cfg)
        self.assertEqual(s.ai_mode, "off")


class NoDjangoTest(unittest.TestCase):
    def test_agent_does_not_import_django(self):
        agent = Path(__file__).resolve().parent.parent / "agent"
        for py in agent.glob("*.py"):
            self.assertNotRegex(py.read_text(encoding="utf-8"), r"(?m)^\s*(import|from)\s+django", py.name)




class TrendTest(unittest.TestCase):
    """동네 흐름만 보기(trend_only·area_vs_me.none, A의 area_trend 연결)."""

    def setUp(self):
        self.cfg = config()

    def test_trend_only_result(self):
        s, step = answer_all(self.cfg, {"q_purpose": "trend_only"})
        self.assertEqual(s.plan["plan_id"], "trend_only")
        self.assertNotIn("q_amount_kind", [a["question_id"] for a in step.answers])
        r = S.run(s, None, AREA, True, self.cfg)  # 사장님 파일 없음
        self.assertEqual((r.kind, r.comparison["status"]), ("result", "reference_only"))
        self.assertIsNone(r.comparison["my_change_pct"])
        self.assertIsNone(r.comparison["gap_pp"])
        self.assertIn("같은 동네·업종 카드 이용액: 최근 3개월이 직전 3개월보다 +5.0%", r.sentences)
        self.assertFalse(any("내 가게" in line for line in r.sentences))
        self.assertFalse(r.card_offer)  # 샘플 출처

    def test_no_data_goes_to_trend(self):
        s, _ = answer_all(self.cfg, {"q_amount_kind": "none"})
        self.assertEqual(s.plan["plan_id"], "area_vs_me.none")
        self.assertEqual(S.run(s, None, AREA, True, self.cfg).comparison["status"], "reference_only")

    def test_trend_hold_asks_area_again(self):
        s, _ = answer_all(self.cfg, {"q_purpose": "trend_only"})
        s.slots["biz_cd"] = "I56111"  # 샘플 지역 파일에 없는 업종 → hold
        r = S.run(s, None, AREA, True, self.cfg)
        self.assertEqual(r.kind, "hold")
        self.assertEqual((r.hold_guide[0]["action"], r.hold_guide[0]["question_id"]), ("reask", "q_area"))

    def test_status_change_then_trend(self):
        """개업·휴업 → 보류 → '흐름만'으로 다시 묻기 → 동네 흐름 결과 (시연 장면)."""
        s, _ = answer_all(self.cfg, {"q_changes": "opened"})
        held = S.run(s, OWNER_NORMAL, AREA, True, self.cfg)
        qid = held.hold_guide[0]["question_id"]
        s, step = S.rerun(s, {"kind": "reask", "question_id": qid}, self.cfg)
        s, step = S.answer(s, step.question_id, self.cfg, value="trend_only")
        self.assertEqual(step.kind, "ready")
        self.assertEqual(S.run(s, None, AREA, True, self.cfg).comparison["status"], "reference_only")

    def test_trend_sentences_no_banned(self):
        s, _ = answer_all(self.cfg, {"q_purpose": "trend_only"})
        for line in S.run(s, None, AREA, True, self.cfg).sentences:
            self.assertFalse(report_text.has_banned(line), line)


if __name__ == "__main__":
    unittest.main()
