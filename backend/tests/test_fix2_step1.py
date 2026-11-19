"""FIX2 STEP 1: 판정 문장·이유 안내·샘플 고정."""

import unittest
from decimal import Decimal as D

from backend.agent import report_text, session as S
from backend.engine.contracts import ComparisonResult, ExportCheck, Period
from backend.agent.config import AgentConfig

PERIOD = Period(prior=("202401", "202403"), recent=("202404", "202406"))


def make(m, a, g):
    return ComparisonResult(
        status="comparable", period=PERIOD, my_change_pct=D(m), area_change_pct=D(a), gap_pp=D(g),
        export_check=ExportCheck(passed=True),
    )


class VerdictTest(unittest.TestCase):
    def test_verdicts(self):
        cases = [
            (("-10", "5", "-15"), "같은 기간 동네·업종은 늘었는데 내 가게는 줄었어요."),
            (("-10", "-5", "-5"), "동네·업종도 줄었지만 내 가게가 더 많이 줄었어요."),
            (("-5", "-10", "5"), "동네·업종 전체가 함께 줄었고, 내 가게는 그보다 덜 줄었어요."),
            (("5", "-5", "10"), "같은 기간 동네·업종은 줄었는데 내 가게는 늘었어요."),
            (("5", "10", "-5"), "내 가게도 늘었지만 동네·업종보다는 덜 늘었어요."),
        ]
        for args, text in cases:
            with self.subTest(text=text):
                self.assertEqual(report_text.render(make(*args))[0], text)
                self.assertFalse(report_text.has_banned(text))

    def test_reason_notice(self):
        self.assertIn(report_text.REASON_UNKNOWN, report_text.render(make("-10", "5", "-15")))
        self.assertNotIn(report_text.REASON_UNKNOWN, report_text.render(make("10", "5", "5")))
        self.assertFalse(report_text.has_banned(report_text.REASON_UNKNOWN))

    def test_trend(self):
        for a, word in (("5", "늘었어요"), ("-5", "줄었어요"), ("0", "그대로예요")):
            r = ComparisonResult(
                status="reference_only", period=PERIOD, area_change_pct=D(a), export_check=ExportCheck(passed=True)
            )
            self.assertIn(word, report_text.render_trend(r)[0])


class SampleFixedTest(unittest.TestCase):
    def test_sample_skips_area_biz(self):
        s, step = S.start("sales_drop", AgentConfig(enabled=False, sample_mode=True))
        self.assertEqual(step.question_id, "q_purpose")
        self.assertEqual((s.slots["area"], s.slots["biz_cd"]), ("샘플동", "S00000"))

    def test_non_sample_asks_area(self):
        _, step = S.start("sales_drop", AgentConfig(enabled=False, sample_mode=False))
        self.assertEqual(step.question_id, "q_area")
