"""BC카드 원본 → 동네·업종 월 합계 (backend/engine/bc.py). 값은 모두 테스트용 가짜."""

import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from backend.engine import bc

HEADER = "기준연월,관광객구분,읍면동코드,읍면동명,지역명,업종명,소비금액(원)"


class BcSeriesTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def write(self, lines, name="BC카드 개인_업종별 데이터_테스트.csv"):
        path = self.dir / name
        path.write_text("\n".join([HEADER, *lines]) + "\n", encoding="utf-8-sig")
        return path

    def test_sums_all_tourist_types_in_same_city_and_category(self):
        path = self.write([
            "202601,도민,1,연동,제주시 동지역,음식점업,100",
            "202601,내국인 관광객,1,연동,제주시 동지역,음식점업,\"1,000\"",
            "202601,외국인 관광객,1,연동,제주시 동지역,음식점업,10",
            "202601,도민,1,연동,제주시 동지역,소매업,5",          # 다른 큰 분류
            "202601,도민,2,월평동,서귀포시 동지역,음식점업,7",    # 다른 시
            "202602,도민,1,연동,제주시 동지역,음식점업,200",
        ])
        self.assertEqual(bc.build_bc_series(path, "제주시 연동", "I56111"),
                         {"202601": Decimal(1110), "202602": Decimal(200)})

    def test_same_dong_name_in_other_city_is_not_mixed(self):
        path = self.write([
            "202601,도민,1,월평동,제주시 동지역,음식점업,1",
            "202601,도민,2,월평동,서귀포시 동지역,음식점업,9",
        ])
        self.assertEqual(bc.build_bc_series(path, "서귀포시 월평동", "I56111"), {"202601": Decimal(9)})

    def test_bad_amount_makes_month_unknown_not_zero(self):
        path = self.write([
            "202601,도민,1,연동,제주시 동지역,음식점업,100",
            "202601,내국인 관광객,1,연동,제주시 동지역,음식점업,",
            "202601,외국인 관광객,1,연동,제주시 동지역,음식점업,10",
        ])
        self.assertEqual(bc.build_bc_series(path, "제주시 연동", "I56111"), {"202601": None})

    def test_unknown_area_or_unmapped_biz_gives_nothing(self):
        path = self.write(["202601,도민,1,연동,제주시 동지역,음식점업,100"])
        self.assertEqual(bc.build_bc_series(path, "제주시 노형동", "I56111"), {})
        self.assertEqual(bc.build_bc_series(path, "제주시 연동", "Z99999"), {})

    def test_write_csv_and_find_raw(self):
        path = self.write(["202601,도민,1,연동,제주시 동지역,음식점업,100"])
        self.assertEqual(bc.find_raw(self.dir), path)
        self.assertIsNone(bc.find_raw(self.dir / "없음"))
        out = self.dir / "area.csv"
        self.assertEqual(bc.write_bc_area_csv(path, "제주시 연동", "I56111", out), 1)
        self.assertEqual(out.read_text(encoding="utf-8-sig").splitlines()[1],
                         "202601,제주시 연동,I56111,,전체,100,bc_card")


if __name__ == "__main__":
    unittest.main()
