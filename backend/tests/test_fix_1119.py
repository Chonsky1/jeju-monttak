"""11/19 서버 테스트 지적 반영: 목록 밖 답 안내(help), 허브 자료 한계 문장."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from backend.agent import session as S
from backend.agent.slots import load
from backend.engine.pipeline import area_trend
from backend.tests.agent_helpers import AREA, FakeAdapter, answer_all, config, start_asking


class MissHelpTest(unittest.TestCase):
    def test_other_text_not_in_dictionary_explains_reason_once(self):
        cfg = config()
        miss_help = load("fallback/questions.json")["miss_help"]
        s, step = start_asking("sales_drop", cfg)
        self.assertEqual(step.question_id, "q_area")
        s, step = S.answer(s, "q_area", cfg, other_text="없는동네")
        self.assertEqual((step.question_id, step.help), ("q_area", miss_help))
        s, step = S.answer(s, "q_area", cfg, value="샘플동")
        self.assertNotEqual(step.help, miss_help)
        self.assertNotIn("miss_notice", s.pending)

    def test_second_miss_holds_without_notice(self):
        cfg = config()
        s, _ = start_asking("sales_drop", cfg)
        S.answer(s, "q_area", cfg, other_text="없는동네")
        s, step = S.answer(s, "q_area", cfg, other_text="없는동네")
        self.assertNotEqual(step.question_id, "q_area")
        self.assertNotIn("miss_notice", s.pending)


class HubLimitTest(unittest.TestCase):
    def test_hub_source_gets_last_month_limit(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        path = d / "area.csv"
        rows = ["ym,area,biz_cd,amount,source"]
        rows += [f"2021{m:02d},샘플동,S00000,{100 + m},hub_mashup" for m in range(1, 6)] + ["202012,샘플동,S00000,99,hub_mashup"]
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        limits = area_trend(str(path), "샘플동", "S00000", is_sample=False).limits
        self.assertIn("동네 자료는 제주데이터허브 매쉬업의 같은 동네·업종 카드 이용액이며, 2021년 5월까지만 있습니다.", limits)

    def test_sample_source_has_no_hub_limit(self):
        limits = area_trend(AREA, "샘플동", "S00000", is_sample=True).limits
        self.assertFalse(any("허브" in x for x in limits))


class OffTopicTextTest(unittest.TestCase):
    """SH-022: AI가 다듬은 질문 문장에 그 질문의 핵심어가 없으면 고정 문구로 바꾼다."""

    def _step(self, text):
        # q_amount_kind까지 답한 뒤 AI가 q_amount_kind 문장을 주는 경우
        fake = FakeAdapter(lambda req: {"next_question_id": "q_amount_kind", "text": text, "made_by": "llm"})
        s, step = start_asking("sales_drop", config())
        cfg = config(fake)
        for qid, value in (("q_area", "샘플동"), ("q_biz", "S00000"), ("q_purpose", "area_vs_me")):
            s, step = S.answer(s, qid, config(), value=value)
        s.current = None
        step = S.clarify.next_question(s, cfg)
        return s, step

    def test_off_topic_text_replaced_by_fixed_text(self):
        s, step = self._step("평소 어느 정도의 매출을 올리고 계신지 알려주세요.")
        self.assertEqual(step.text, next(q for q in load("fallback/questions.json")["questions"] if q["id"] == "q_amount_kind")["text"])
        self.assertIn("off_topic", [v for t in s.trace for v in t.get("violations", [])])

    def test_on_topic_text_kept(self):
        _, step = self._step("가져오신 카드 매출 자료가 어떤 건가요?")
        self.assertEqual(step.text, "가져오신 카드 매출 자료가 어떤 건가요?")


class HoldNowTest(unittest.TestCase):
    """SH-023: 보류가 정해지는 답을 고르면 질문 없이 바로 ready(hold_now), 파일 없이 run이 보류를 낸다."""

    def test_not_listed_area(self):
        cfg = config()
        s, step = start_asking("sales_drop", cfg)
        s, step = S.answer(s, "q_area", cfg, value="not_listed")
        self.assertEqual((step.kind, step.hold_now), ("ready", True))
        r = S.run(s, None, None, False, cfg)
        self.assertEqual((r.kind, r.comparison["hold_reasons"][0]["code"]), ("hold", "AREA_BOUNDARY_MISMATCH"))

    def test_change_hold_answers(self):
        for value in ("opened", "closed_temp", "channel_change"):
            s, step = answer_all(config(), {"q_changes": value})
            self.assertTrue(step.hold_now, value)
            r = S.run(s, None, AREA, True, config())
            self.assertEqual((r.kind, r.comparison["hold_reasons"][0]["code"]), ("hold", "STATUS_OR_CHANNEL_CHANGE"))

    def test_normal_flow_is_not_hold_now(self):
        _, step = answer_all(config())
        self.assertEqual((step.kind, step.hold_now), ("ready", False))


class MonthFactsTest(unittest.TestCase):
    """SH-024: 보류 문구에 내 파일의 빠진 달, 비교 자료 기간(금액 없음)."""

    def _hold(self, rows):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        path = d / "owner.csv"
        path.write_text("ym,amount\n" + "\n".join(f"{ym},{amount}" for ym, amount in rows) + "\n", encoding="utf-8")
        s, _ = answer_all(config())
        r = S.run(s, str(path), AREA, True, config())
        self.assertEqual(r.kind, "hold")
        return r.comparison["hold_reasons"][0]["fix"]

    def test_missing_month_listed(self):
        fix = self._hold([(f"2021{m:02d}", 1000) for m in (1, 2, 3, 5)] + [("202012", 1000)])
        self.assertIn(" 내 파일에 없는 달: 2021-04.", fix)

    def test_no_overlap_shows_area_period(self):
        fix = self._hold([(f"2019{m:02d}", 1000) for m in range(1, 7)])
        self.assertIn(" 비교 자료가 있는 기간: 2020-10~2021-05.", fix)

    def test_trend_fix_has_no_month_facts(self):
        from backend.engine.compare import _fix_text_trend, trend
        self.assertEqual(trend({}).hold_reasons[0].fix, _fix_text_trend(3)["NO_AREA_DATA"])  # 자료가 아예 없으면 SH-033
