"""11/19 서버 테스트 지적 반영: 목록 밖 답 안내(help), 허브 자료 한계 문장."""

import shutil
import tempfile
import unittest
from pathlib import Path

from backend.agent import session as S
from backend.agent.slots import load
from backend.engine.pipeline import area_trend
from backend.tests.agent_helpers import AREA, config


class MissHelpTest(unittest.TestCase):
    def test_other_text_not_in_dictionary_explains_reason_once(self):
        cfg = config()
        miss_help = load("fallback/questions.json")["miss_help"]
        s, step = S.start("sales_drop", cfg)
        self.assertEqual(step.question_id, "q_area")
        s, step = S.answer(s, "q_area", cfg, other_text="한림읍")
        self.assertEqual((step.question_id, step.help), ("q_area", miss_help))
        s, step = S.answer(s, "q_area", cfg, value="샘플동")
        self.assertNotEqual(step.help, miss_help)
        self.assertNotIn("miss_notice", s.pending)

    def test_second_miss_holds_without_notice(self):
        cfg = config()
        s, _ = S.start("sales_drop", cfg)
        S.answer(s, "q_area", cfg, other_text="한림읍")
        s, step = S.answer(s, "q_area", cfg, other_text="한림읍")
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
