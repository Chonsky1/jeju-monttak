"""기간 불일치 시나리오 (데이터 보강 B2 확인): 허브 매쉬업으로 보류 → BC카드 자료로 switch_source → 판정.

실제 공개 데이터가 있는 PC에서만 돈다. 데이터는 레포에 넣지 않는다.
    JEJU_DATA_DIR=<허브 매쉬업·BC카드 CSV 폴더> python -m unittest backend.tests.test_agent_period_mismatch
환경 변수가 없으면 건너뛴다. 중간 파일은 임시 폴더에 만들고 끝나면 지운다. 원본 행·금액은 출력하지 않는다.
사장님 매출은 이 테스트가 만든 가짜 값이다.
"""

import csv
import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from backend.agent import session as S
from backend.engine import biz_map
from backend.engine.mashup import build_area_series
from backend.engine.prepare_hub import RAW_PATTERN, write_area_csv
from backend.tests.agent_helpers import answer_all, config

DATA_DIR = os.environ.get("JEJU_DATA_DIR")
BC_PATTERN = "BC카드*업종별*.csv"
AREA, BIZ = "제주시 연동", "I56111"
BC_SOURCE = "bc_card"  # 등록표 코드 가정(A가 확정)
OWNER_MONTHS = ("202604", "202605", "202606", "202607", "202608", "202609")  # 허브(~202105) 밖, BC(~202610) 안


def _write_bc_area_csv(bc_path, out_path):
    """BC카드 원본 → 표준 지역 CSV(동네 1곳·BC 큰 분류 1개, 월 합계).

    shortcut: 테스트 전용 변환. BC 큰 분류(음식점업) 합계를 세세분류 코드(I56111) 행으로 쓴다.
    A의 등록표 변환이 생기면 그것으로 바꾼다. 같은 키에 행이 여러 개라 모두 더한다(합산이 맞는지 팀 확인 필요).
    """
    city, dong = AREA.split(" ", 1)
    bc_nm = biz_map.bc_of(BIZ)["bc_nm"]
    months = {}
    with open(bc_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row["읍면동명"] == dong and row["지역명"].startswith(city) and row["업종명"] == bc_nm:
                ym = row["기준연월"]
                months[ym] = months.get(ym, Decimal(0)) + Decimal(row["소비금액(원)"].replace(",", ""))
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(("ym", "area", "biz_cd", "amount", "source"))
        for ym in sorted(months):
            w.writerow((ym, AREA, BIZ, str(months[ym]), BC_SOURCE))
    return len(months)


@unittest.skipUnless(DATA_DIR, "JEJU_DATA_DIR이 없으면 건너뜀(실제 공개 데이터 필요)")
class PeriodMismatchScenarioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp, data = Path(cls.tmp.name), Path(DATA_DIR)
        cls.hub_csv = tmp / "hub_area.csv"
        write_area_csv(build_area_series(sorted(data.glob(RAW_PATTERN)), BIZ, [AREA]), cls.hub_csv)
        cls.bc_csv = tmp / "bc_area.csv"
        cls.bc_months = _write_bc_area_csv(next(data.glob(BC_PATTERN)), cls.bc_csv)
        cls.owner_csv = tmp / "owner.csv"
        with open(cls.owner_csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(("ym", "amount"))
            for i, ym in enumerate(OWNER_MONTHS):
                w.writerow((ym, 10_000_000 - i * 300_000))  # 가짜 값, 매달 조금씩 감소

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _hold_then_switch(self, amount_kind):
        cfg = config()
        s, _ = answer_all(cfg, {"q_area": AREA, "q_biz": BIZ, "q_amount_kind": amount_kind})
        held = S.run(s, str(self.owner_csv), str(self.hub_csv), False, cfg)
        s.pending["switch_sources"] = [BC_SOURCE]  # B4가 채울 자리
        after = S.rerun(s, {"kind": "switch_source", "source": BC_SOURCE}, cfg, str(self.owner_csv), str(self.bc_csv), False)
        return held, after

    def test_bc_data_covers_owner_months(self):
        self.assertGreaterEqual(self.bc_months, 6)

    def test_hub_period_mismatch_holds_without_numbers(self):
        held, _ = self._hold_then_switch("card")
        self.assertEqual(held.kind, "hold")
        c = held.comparison
        self.assertEqual(c["status"], "hold")
        self.assertEqual([r["code"] for r in c["hold_reasons"]], ["INSUFFICIENT_COMMON_MONTHS"])
        self.assertEqual((c["my_change_pct"], c["area_change_pct"], c["gap_pp"]), (None, None, None))

    def test_switch_to_bc_card_is_comparable(self):
        _, after = self._hold_then_switch("card")
        c = after.comparison
        self.assertEqual((after.kind, c["status"]), ("result", "comparable"))
        self.assertEqual(c["period"], {"recent": ["202607", "202609"], "prior": ["202604", "202606"]})
        self.assertIsNotNone(c["area_change_pct"])
        self.assertTrue(c["export_check"]["passed"])
        self.assertEqual([s["source"] for s in c["sources"]], [BC_SOURCE])

    def test_switch_to_bc_with_total_sales_is_reference_only(self):
        _, after = self._hold_then_switch("total")
        self.assertEqual(after.comparison["status"], "reference_only")


if __name__ == "__main__":
    unittest.main()
