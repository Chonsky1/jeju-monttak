"""최소 계산 엔진 테스트 — 기대값은 backend/tests/기대값_BE-003.md (손 계산).

실행 (레포 루트에서): python -m unittest discover -s backend/tests -t .
표준 라이브러리 unittest로 작성했다. pytest로도 그대로 돌아간다.
"""

import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from backend.engine import errors
from backend.engine.contracts import (
    HOLD_BASE_AMOUNT_NONPOSITIVE,
    HOLD_INSUFFICIENT_COMMON_MONTHS,
    HOLD_TOTAL_UNCERTAIN,
    STATUS_COMPARABLE,
    STATUS_HOLD,
    STATUS_REFERENCE_ONLY,
)
from backend.engine.pipeline import LIMIT_SAMPLE, diagnose

DATA = Path(__file__).resolve().parent.parent / "data"
OWNER_NORMAL = DATA / "sample_owner_normal.csv"
OWNER_MISSING_APR = DATA / "sample_owner_missing_apr.csv"
AREA = DATA / "sample_area_series.csv"
AREA_NAME = "샘플동"
BIZ_CD = "S00000"


def run(owner_path, kind="card", area_path=AREA):
    return diagnose(owner_path, area_path, AREA_NAME, BIZ_CD, kind, is_sample=True)


class TempFiles(unittest.TestCase):
    """테스트 안에서 잠깐 쓰는 CSV를 만들고 끝나면 지운다."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, text, encoding="utf-8"):
        path = os.path.join(self._tmp.name, name)
        with open(path, "w", encoding=encoding, newline="") as f:
            f.write(text)
        return path

    def owner_with(self, april_amount, base_zero=False):
        """정상 파일과 같되 4월 금액(과 직전 3개월)을 바꾼 사장님 CSV."""
        prior = ("0", "0", "0") if base_zero else ("10000000", "6000000", "14000000")
        lines = [
            "ym,amount",
            "202011,11000000",
            f"202012,{prior[0]}",
            f"202101,{prior[1]}",
            f"202102,{prior[2]}",
            "202103,9000000",
            f"202104,{april_amount}",
            "202105,12000000",
        ]
        return self.write("owner.csv", "\n".join(lines) + "\n")


class NormalCase(unittest.TestCase):
    """기대값 3절: 정상 비교."""

    def test_card_is_comparable_with_hand_calculated_values(self):
        result = run(OWNER_NORMAL, "card")
        self.assertEqual(result.status, STATUS_COMPARABLE)
        self.assertEqual(result.my_change_pct, Decimal("-10.0"))
        self.assertEqual(result.area_change_pct, Decimal("5.0"))
        self.assertEqual(result.gap_pp, Decimal("-15.0"))
        self.assertEqual(result.period.prior, ("202012", "202102"))
        self.assertEqual(result.period.recent, ("202103", "202105"))
        self.assertEqual(result.hold_reasons, [])
        self.assertIn(LIMIT_SAMPLE, result.limits)
        self.assertTrue(result.export_check.passed)

    def test_not_monthly_average(self):
        # 월별 증감률 평균(약 -8.1)이 아니라 3개월 합 기준(-10.0)이어야 한다.
        self.assertNotEqual(run(OWNER_NORMAL).my_change_pct, Decimal("-8.1"))

    def test_total_sales_is_reference_only(self):
        result = run(OWNER_NORMAL, "total")
        self.assertEqual(result.status, STATUS_REFERENCE_ONLY)
        self.assertEqual(result.gap_pp, Decimal("-15.0"))
        self.assertTrue(any("참고로만" in text for text in result.limits))

    def test_to_dict_matches_contract_shape(self):
        data = run(OWNER_NORMAL).to_dict()
        self.assertEqual(
            set(data),
            {"status", "period", "span_months", "my_change_pct", "area_change_pct", "gap_pp",
             "hold_reasons", "limits", "sources", "export_check"},
        )
        self.assertEqual(data["period"], {"recent": ["202103", "202105"], "prior": ["202012", "202102"]})
        self.assertEqual(data["gap_pp"], -15.0)


class HoldCase(TempFiles):
    """기대값 4절: 4월 누락, 그리고 빈 칸·0원 보류."""

    def test_missing_april_row_is_hold(self):
        result = run(OWNER_MISSING_APR)
        self.assertEqual(result.status, STATUS_HOLD)
        self.assertEqual([r.code for r in result.hold_reasons], [HOLD_INSUFFICIENT_COMMON_MONTHS])
        self.assertTrue(result.hold_reasons[0].fix)
        self.assertIsNone(result.my_change_pct)
        self.assertIsNone(result.area_change_pct)
        self.assertIsNone(result.gap_pp)
        self.assertEqual(result.period.prior, ("202012", "202102"))
        self.assertEqual(result.period.recent, ("202103", "202105"))
        self.assertIn(LIMIT_SAMPLE, result.limits)

    def test_blank_april_amount_is_total_uncertain_not_zero(self):
        # 4월 행은 있고 금액만 빈 칸 → 0으로 계산(-30.0)하지 않고 보류.
        result = run(self.owner_with(""))
        self.assertEqual(result.status, STATUS_HOLD)
        self.assertEqual([r.code for r in result.hold_reasons], [HOLD_TOTAL_UNCERTAIN])
        self.assertIsNone(result.my_change_pct)

    def test_zero_base_is_hold(self):
        result = run(self.owner_with("6000000", base_zero=True))
        self.assertEqual([r.code for r in result.hold_reasons], [HOLD_BASE_AMOUNT_NONPOSITIVE])


class InputCase(TempFiles):
    """E1·E4: 인코딩과 입력 오류."""

    def test_cp949_area_file_reads_same(self):
        text = AREA.read_text(encoding="utf-8")
        cp949_area = self.write("area_cp949.csv", text, encoding="cp949")
        self.assertEqual(run(OWNER_NORMAL, area_path=cp949_area).gap_pp, Decimal("-15.0"))

    def test_ym_with_dash_and_amount_with_commas(self):
        path = self.write(
            "owner.csv",
            'ym,amount\n2020-12,"10,000,000"\n2021-01,"6,000,000"\n2021-02,"14,000,000"\n'
            '2021-03,"9,000,000"\n2021-04,"6,000,000"\n2021-05,"12,000,000"\n',
        )
        self.assertEqual(run(path).my_change_pct, Decimal("-10.0"))

    def test_bad_amount_error_has_no_value(self):
        path = self.write("owner.csv", "ym,amount\n202101,SECRET123\n")
        with self.assertRaises(errors.EngineError) as caught:
            run(path)
        self.assertEqual(caught.exception.code, errors.BAD_AMOUNT)
        self.assertEqual(caught.exception.line, 2)
        self.assertNotIn("SECRET123", str(caught.exception))

    def test_missing_column(self):
        path = self.write("owner.csv", "month,sales\n202101,100\n")
        with self.assertRaises(errors.EngineError) as caught:
            run(path)
        self.assertEqual(caught.exception.code, errors.HEADER_MISMATCH)

    def test_duplicate_month(self):
        path = self.write("owner.csv", "ym,amount\n202101,100\n202101,200\n")
        with self.assertRaises(errors.EngineError) as caught:
            run(path)
        self.assertEqual(caught.exception.code, errors.DUPLICATE_MONTH)

    def test_empty_file(self):
        path = self.write("owner.csv", "ym,amount\n")
        with self.assertRaises(errors.EngineError) as caught:
            run(path)
        self.assertEqual(caught.exception.code, errors.EMPTY_FILE)


if __name__ == "__main__":
    unittest.main()
