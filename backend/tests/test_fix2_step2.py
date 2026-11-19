"""FIX2 STEP 2 테스트: 동네 43개·업종 큰 분류 고르기, 기타 칸 삭제, 비교 기간 3·6·12개월."""
import json
import unittest
from decimal import Decimal
from pathlib import Path

from backend.agent import session as S, slots
from backend.agent.config import AgentConfig
from backend.engine.compare import compare, trend
from backend.engine.contracts import HOLD_INSUFFICIENT_COMMON_MONTHS, STATUS_COMPARABLE, STATUS_HOLD
from backend.tests.agent_helpers import AREA, OWNER_NORMAL, answer_all, config

ENGINE = Path(__file__).resolve().parent.parent / "engine"
BC_GROUPS = ["음식점업", "소매업", "숙박업", "예술스포츠여가업", "기타서비스업"]


def months24():
    """202001~202112 (24개월)."""
    return [f"{y}{m:02d}" for y in (2020, 2021) for m in range(1, 13)]


def series24(fn):
    return {ym: Decimal(fn(i)) for i, ym in enumerate(months24())}


class DictionaryTest(unittest.TestCase):
    def test_area_43_with_city_groups(self):
        choices = slots.choices_for("q_area", False)
        self.assertEqual(len(choices), 43)
        self.assertEqual(sum(c["group"] == "제주시" for c in choices), 26)
        self.assertEqual(sum(c["group"] == "서귀포시" for c in choices), 17)
        for c in choices:
            self.assertEqual(c["value"].split(" ")[0], c["group"])
            self.assertEqual(c["value"], f'{c["group"]} {c["label"]}')

    def test_biz_all_bc_mapped_with_group(self):
        bm = json.loads((ENGINE / "biz_map.json").read_text(encoding="utf-8"))
        high_price = {"G47130", "I55111", "I55113", "R91121", "R91249"}  # 고가 업종은 목록에서 뺐다(11/20 사용자 결정)
        want = {b["biz_cd"] for b in bm["biz"] if b.get("bc_cd")} - high_price
        choices = slots.choices_for("q_biz", False)
        self.assertEqual({c["value"] for c in choices}, want)
        self.assertTrue(all(c["group"] in BC_GROUPS for c in choices))
        self.assertEqual([c["group"] for c in choices], sorted((c["group"] for c in choices), key=BC_GROUPS.index))

    def test_sample_entries_only_in_sample_mode(self):
        self.assertEqual(len(slots.choices_for("q_area", True)), 44)
        self.assertNotIn("샘플동", [c["value"] for c in slots.choices_for("q_area", False)])

    def test_no_other_input(self):
        qs = slots.questions()
        self.assertFalse(qs["q_area"]["allow_other"])
        self.assertFalse(qs["q_biz"]["allow_other"])
        _, step = S.start("sales_drop", AgentConfig(enabled=False))
        self.assertFalse(step.allow_other)

    def test_other_questions_have_no_group(self):
        self.assertTrue(all("group" not in c for c in slots.choices_for("q_span", False)))

    def test_label_of_area_keeps_full_name(self):
        self.assertEqual(slots.label_of("q_area", "제주시 연동"), "제주시 연동")


class SpanEngineTest(unittest.TestCase):
    def test_compare_each_span(self):
        mine = series24(lambda i: 100 + i)
        area = series24(lambda i: 200 + 2 * i)
        for span in (3, 6, 12):
            r = compare(mine, area, "card", span)
            self.assertEqual(r.status, STATUS_COMPARABLE)
            self.assertEqual(r.span_months, span)
            months = months24()
            self.assertEqual(r.period.recent, (months[-span], months[-1]))
            self.assertEqual(r.period.prior, (months[-2 * span], months[-span - 1]))
            prior = sum(100 + i for i in range(24 - 2 * span, 24 - span))
            recent = sum(100 + i for i in range(24 - span, 24))
            want = ((Decimal(recent) - prior) / prior * 100).quantize(Decimal("0.1"))
            self.assertEqual(r.my_change_pct, want)
            self.assertEqual(r.to_dict()["span_months"], span)

    def test_trend_span_and_hand_value(self):
        area = series24(lambda i: 100 if i < 12 else 110)  # 12개월 비교: 1200 → 1320 = +10.0%
        r = trend(area, 12)
        self.assertEqual((r.span_months, r.area_change_pct), (12, Decimal("10.0")))

    def test_not_enough_months_holds_with_fix(self):
        short = {ym: Decimal(100) for ym in months24()[6:]}  # 18개월
        r = compare(short, short, "card", 12)
        self.assertEqual(r.status, STATUS_HOLD)
        self.assertEqual(r.hold_reasons[0].code, HOLD_INSUFFICIENT_COMMON_MONTHS)
        self.assertIn("24개월", r.hold_reasons[0].fix)
        self.assertEqual(r.span_months, 12)
        self.assertEqual(compare(short, short, "card", 6).status, STATUS_COMPARABLE)

    def test_bad_span_raises(self):
        s = series24(lambda i: 100)
        with self.assertRaises(ValueError):
            compare(s, s, "card", 5)
        with self.assertRaises(ValueError):
            trend(s, 5)


class SpanAgentTest(unittest.TestCase):
    def test_span_question_follows_purpose(self):
        cfg = AgentConfig(enabled=False)
        s, step = S.start("sales_drop", cfg)
        for qid, value in (("q_area", "제주시 연동"), ("q_biz", "I56111"), ("q_purpose", "area_vs_me")):
            self.assertEqual(step.question_id, qid)
            s, step = S.answer(s, qid, cfg, value=value)
        self.assertEqual(step.question_id, "q_span")
        self.assertEqual([c["value"] for c in step.choices], ["3", "6", "12"])
        s, step = S.answer(s, "q_span", cfg, value="6")
        self.assertEqual(step.question_id, "q_amount_kind")
        with self.assertRaises(ValueError):
            S.answer(s, "q_amount_kind", cfg, value="x")

    def test_sample_mode_skips_span_and_uses_three(self):
        s, step = answer_all(config())
        self.assertNotIn("q_span", s.asked)
        self.assertEqual(s.slots["span"], "3")
        result = S.run(s, OWNER_NORMAL, AREA, True, config())
        self.assertEqual(result.comparison["span_months"], 3)
        self.assertTrue(any("최근 3개월(내 가게)" in t for t in result.sentences))

    def test_run_uses_chosen_span(self):
        s, _ = answer_all(config())
        s.slots["span"] = "6"  # 샘플 CSV는 6개월 치뿐이라 보류 → span이 엔진까지 간 것을 보류 결과로 확인
        result = S.run(s, OWNER_NORMAL, AREA, True, config())
        self.assertEqual(result.comparison["span_months"], 6)
        self.assertEqual(result.kind, "hold")
        self.assertIn("12개월", result.comparison["hold_reasons"][0]["fix"])


if __name__ == "__main__":
    unittest.main()
