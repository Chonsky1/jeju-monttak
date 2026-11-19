"""agent 되물음·슬롯 테스트 (G2·G3-1·G4).

실행 (레포 루트에서): python -m unittest discover -s backend/tests -t .
"""

import json
import unittest
from unittest import mock

from backend.agent import session as S
from backend.agent import slots
from backend.tests.agent_helpers import SECRET, config, start_asking


class BizChoicesTest(unittest.TestCase):
    def test_choices_have_bc_category(self):
        """업종 선택지에는 BC 큰 분류가 있는 업종만 둔다. 운송업 4개(BC 대응 없음)는 넣지 않는다(11/19 팀 결정)."""
        from backend.engine import biz_map

        for b in slots.bizs(sample_mode=False):
            self.assertIsNotNone(biz_map.bc_of(b["biz_cd"]), b["biz_cd"])


class MatchTest(unittest.TestCase):
    def test_alias_and_spaces(self):
        self.assertEqual(slots.match("area", " 애 월 "), ["제주시 애월읍"])
        self.assertEqual(slots.match("biz", "한식당"), ["I56111"])

    def test_ambiguous_biz_gives_candidates_only(self):
        self.assertEqual(sorted(slots.match("biz", "식료품 가게")), ["G47121", "G47122"])

    def test_sample_only_hidden_without_sample_mode(self):
        self.assertEqual(slots.match("area", "샘플"), [])
        self.assertEqual(slots.match("area", "샘플", sample_mode=True), ["샘플동"])


class ClarifyTest(unittest.TestCase):
    def setUp(self):
        self.cfg = config()

    def test_one_candidate_needs_confirm(self):
        s, step = start_asking("sales_drop", self.cfg)
        s, step = S.answer(s, "q_area", self.cfg, value="샘플동")
        s, step = S.answer(s, "q_biz", self.cfg, other_text="백반")
        self.assertEqual((step.kind, step.question_id), ("confirm", "q_biz_confirm"))
        self.assertNotIn("biz_cd", s.slots)
        s, step = S.answer(s, "q_biz_confirm", self.cfg, value="yes")
        self.assertEqual(s.slots["biz_cd"], "I56111")
        self.assertEqual(step.question_id, "q_purpose")

    def test_two_candidates_ask_pick(self):
        s, step = start_asking("sales_drop", self.cfg)
        s, step = S.answer(s, "q_area", self.cfg, value="샘플동")
        s, step = S.answer(s, "q_biz", self.cfg, other_text="식료품 가게")
        self.assertEqual(step.question_id, "q_biz_pick")
        self.assertEqual(sorted(c["value"] for c in step.choices), ["G47121", "G47122"])
        self.assertEqual(step.extra_choice["value"], "hard_to_pick")
        s, step = S.answer(s, "q_biz_pick", self.cfg, value="hard_to_pick")
        self.assertEqual(s.slot_state["biz_cd"], slots.HOLD)
        self.assertEqual(s.hold_codes["biz_cd"], "MULTIPLE_BIZ_MAPPING")

    def test_no_infinite_loop_on_unknown_area(self):
        s, step = start_asking("sales_drop", self.cfg)
        asks = 0
        while step.question_id == "q_area":
            asks += 1
            self.assertLess(asks, 3)
            s, step = S.answer(s, "q_area", self.cfg, other_text="없는동네")
        self.assertEqual(asks, 2)
        self.assertEqual(s.hold_codes["area"], "AREA_BOUNDARY_MISMATCH")

    def test_extra_choice_area(self):
        s, step = start_asking("sales_drop", self.cfg)
        self.assertEqual(step.extra_choice, {"label": "목록에 없어요", "value": "not_listed"})
        s, step = S.answer(s, "q_area", self.cfg, value="not_listed")
        self.assertEqual(s.slot_state["area"], slots.HOLD)
        self.assertEqual((step.kind, step.hold_now), ("ready", True))  # SH-023

    def test_area_label_has_city(self):
        _, step = start_asking("sales_drop", config())
        self.assertIn({"label": "연동", "value": "제주시 연동", "group": "제주시"}, step.choices)

    def test_unavailable_choices_hidden(self):
        # area_trend.available=false → "흐름만"·"자료가 없어요" 없음 (v3). 켜져 있으면 보임
        self.assertEqual([c["value"] for c in slots.choices_for("q_purpose", False)], ["area_vs_me", "trend_only"])
        with mock.patch("backend.agent.slots.tool_available", lambda name: name != "area_trend"):
            self.assertEqual([c["value"] for c in slots.choices_for("q_purpose", False)], ["area_vs_me"])
            self.assertEqual([c["value"] for c in slots.choices_for("q_amount_kind", False)], ["card", "total"])

    def test_other_text_not_kept(self):
        s, step = start_asking("sales_drop", self.cfg)
        s, step = S.answer(s, "q_area", self.cfg, other_text=SECRET)
        s, step = S.answer(s, "q_area", self.cfg, other_text="애월 " + SECRET)
        self.assertNotIn(SECRET, json.dumps(s.to_dict(), ensure_ascii=False))

    def test_wrong_input_rejected(self):
        s, step = start_asking("sales_drop", self.cfg)
        with self.assertRaises(ValueError):
            S.answer(s, "q_biz", self.cfg, value="S00000")  # 지금 묻는 질문이 아님
        with self.assertRaises(ValueError):
            S.answer(s, "q_area", self.cfg, value="서울")  # 선택지 밖

    def test_unsupported_concern(self):
        _, step = start_asking("rent_up", self.cfg)
        self.assertEqual(step.kind, "unsupported")


if __name__ == "__main__":
    unittest.main()
