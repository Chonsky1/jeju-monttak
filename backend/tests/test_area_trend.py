"""area_trend()·trend() 테스트 (SH-012④, R03). 사장님 자료 없이 동네·업종 흐름만.

샘플 지역 파일(backend/data/sample_area_series.csv, 단위 원):
202012~202102 = 400M·380M·420M (합 1,200M), 202103~202105 = 410M·390M·460M (합 1,260M)
→ 증감률 (1260 − 1200) / 1200 = +5.0%. diagnose()의 area_change_pct와 같아야 한다.
"""
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from backend.engine.compare import LIMIT_TREND_ONLY, trend
from backend.engine.contracts import (
    HOLD_BASE_AMOUNT_NONPOSITIVE,
    HOLD_INSUFFICIENT_COMMON_MONTHS,
    HOLD_TOTAL_UNCERTAIN,
    STATUS_HOLD,
    STATUS_REFERENCE_ONLY,
)
from backend.engine.errors import EngineError
from backend.engine.pipeline import LIMIT_SAMPLE, area_trend, diagnose

DATA = Path(__file__).resolve().parent.parent / "data"
SAMPLE_AREA = DATA / "sample_area_series.csv"


def series(*pairs):
    return {ym: (None if v is None else Decimal(v)) for ym, v in pairs}


SIX = [("202012", "400"), ("202101", "380"), ("202102", "420"),
       ("202103", "410"), ("202104", "390"), ("202105", "460")]


class TrendCalcTest(unittest.TestCase):
    def test_six_months_gives_pct(self):
        result = trend(series(*SIX))
        self.assertEqual(result.status, STATUS_REFERENCE_ONLY)
        self.assertEqual(result.area_change_pct, Decimal("5.0"))
        self.assertIsNone(result.my_change_pct)
        self.assertIsNone(result.gap_pp)
        self.assertEqual((result.period.prior, result.period.recent), (("202012", "202102"), ("202103", "202105")))
        self.assertIn(LIMIT_TREND_ONLY, result.limits)

    def test_uses_latest_month_as_end(self):
        # 더 이른 달이 있어도 가장 최근 6개월만 쓴다
        result = trend(series(("202011", "999999"), *SIX))
        self.assertEqual(result.area_change_pct, Decimal("5.0"))

    def test_missing_month_is_hold(self):
        result = trend(series(*[p for p in SIX if p[0] != "202104"]))
        self.assertEqual(result.status, STATUS_HOLD)
        self.assertEqual([r.code for r in result.hold_reasons], [HOLD_INSUFFICIENT_COMMON_MONTHS])
        self.assertIn("동네·업종", result.hold_reasons[0].fix)  # '내 매출' 문구가 아님
        self.assertNotIn("내 매출", result.hold_reasons[0].fix)
        self.assertIsNone(result.area_change_pct)

    def test_blank_month_is_hold_not_zero(self):
        blank = [(ym, None if ym == "202104" else v) for ym, v in SIX]
        result = trend(series(*blank))
        self.assertEqual([r.code for r in result.hold_reasons], [HOLD_TOTAL_UNCERTAIN])

    def test_nonpositive_base_is_hold(self):
        zero_prior = [(ym, "0" if ym <= "202102" else v) for ym, v in SIX]
        result = trend(series(*zero_prior))
        self.assertEqual([r.code for r in result.hold_reasons], [HOLD_BASE_AMOUNT_NONPOSITIVE])

    def test_empty_series_is_hold_without_period(self):
        result = trend({})
        self.assertEqual(result.status, STATUS_HOLD)
        self.assertIsNone(result.period)


class AreaTrendPipelineTest(unittest.TestCase):
    def test_sample_area(self):
        result = area_trend(SAMPLE_AREA, "샘플동", "S00000", is_sample=True)
        data = result.to_dict()
        self.assertEqual(data["status"], "reference_only")
        self.assertEqual(data["area_change_pct"], 5.0)
        self.assertIsNone(data["my_change_pct"])
        self.assertIsNone(data["gap_pp"])
        self.assertEqual(data["limits"][0], LIMIT_SAMPLE)
        self.assertIn(LIMIT_TREND_ONLY, data["limits"])
        self.assertEqual(data["sources"], [{"name": "샘플 동네 데이터", "source": "sample",
                                            "period": "202010~202105", "unit": "원"}])  # SH-014
        self.assertTrue(data["export_check"]["passed"])

    def test_same_area_pct_as_diagnose(self):
        trend_pct = area_trend(SAMPLE_AREA, "샘플동", "S00000", is_sample=True).area_change_pct
        diag_pct = diagnose(DATA / "sample_owner_normal.csv", SAMPLE_AREA, "샘플동", "S00000", "card",
                            is_sample=True).area_change_pct
        self.assertEqual(trend_pct, diag_pct)

    def test_unknown_area_is_hold(self):
        result = area_trend(SAMPLE_AREA, "없는동", "S00000", is_sample=True)
        self.assertEqual(result.status, STATUS_HOLD)
        self.assertEqual(result.sources, [])

    def test_bad_area_file_raises_engine_error(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        bad = tmp / "area.csv"
        bad.write_text("ym,amount\n202101,1\n", encoding="utf-8")
        with self.assertRaises(EngineError) as ctx:
            area_trend(bad, "샘플동", "S00000", is_sample=True)
        self.assertEqual(ctx.exception.code, "HEADER_MISMATCH")


if __name__ == "__main__":
    unittest.main()
