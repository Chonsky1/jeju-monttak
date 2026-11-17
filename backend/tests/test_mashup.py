"""허브 매쉬업 정리(E2·E3)와 월 합계 만들기(E7) 테스트.

진짜 허브 원본은 크고 레포에 없으므로, 같은 열·cp949로 만든 아주 작은 가짜 파일을 쓴다.
설계_기능명세.md 3부에서 확인한 함정(월평동, 2020-04 두 벌, _17 열 추가)을 일부러 넣었다.

실행 (레포 루트에서): python -m unittest discover -s backend/tests -t .
"""

import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

from backend.engine import errors
from backend.engine.mashup import build_area_series
from backend.engine.pipeline import diagnose
from backend.engine.prepare_hub import main as prepare_hub_main

HEADER_14 = [
    "년월", "시도명", "지역구분", "읍면동명", "업종코드", "업종명", "이용자 구분", "관광구분",
    "연령대", "성별", "이용금액", "매장수", "업종명 대분류", "데이터기준일자",
]
HEADER_16 = HEADER_14[:10] + ["이용자수", "이용건수"] + HEADER_14[10:]  # _17 형태

BIZ = "I56111"
OTHER_BIZ = "G47121"
OWNER_NORMAL = Path(__file__).resolve().parent.parent / "data" / "sample_owner_normal.csv"


def row(ym, city, dong, amount, *, biz=BIZ, user="내국인", tour="개별", age="30.0", sex="여성",
        base="2021-07-26"):
    """가짜 매쉬업 한 행 (14열)."""
    return {
        "년월": ym, "시도명": city, "지역구분": "도심", "읍면동명": dong, "업종코드": biz,
        "업종명": "한식 음식점업" if biz == BIZ else "슈퍼마켓", "이용자 구분": user, "관광구분": tour,
        "연령대": age, "성별": sex, "이용금액": amount, "매장수": "999",
        "업종명 대분류": "음식점업", "데이터기준일자": base,
    }


class MashupCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, rows, header=HEADER_14):
        path = self.dir / name
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=header, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            r = dict(r)
            r.setdefault("이용자수", "50")
            r.setdefault("이용건수", "80")
            writer.writerow(r)
        path.write_bytes(buf.getvalue().encode("cp949"))
        return path

    def test_same_dong_name_in_two_cities_stays_separate(self):
        path = self.write("m_20.csv", [
            row("2020-05", "제주시", "월평동", "100"),
            row("2020-05", "서귀포시", "월평동", "7"),
        ])
        got = build_area_series([path], BIZ, ["제주시 월평동", "서귀포시 월평동"])
        self.assertEqual(got["제주시 월평동"].months, {"202005": Decimal("100")})
        self.assertEqual(got["서귀포시 월평동"].months, {"202005": Decimal("7")})

    def test_month_with_two_base_dates_uses_latest_only(self):
        # 2020-04 두 벌: 옛 기준일자 100, 새 기준일자 150 → 150만. 다른 동네 행이 새 기준일자를 알려줘도 같음.
        path = self.write("m_20.csv", [
            row("2020-04", "제주시", "연동", "100", base="2020-12-15"),
            row("2020-04", "제주시", "연동", "150", base="2021-10-07"),
            row("2020-05", "제주시", "연동", "200", base="2021-07-26"),
        ])
        got = build_area_series([path], BIZ, ["제주시 연동"])
        self.assertEqual(got["제주시 연동"].months, {"202004": Decimal("150"), "202005": Decimal("200")})

    def test_identical_duplicate_month_is_not_doubled(self):
        # 실제 _20처럼 두 벌의 금액이 같을 때: 두 배(200)가 아니라 100.
        path = self.write("m_20.csv", [
            row("2020-04", "제주시", "연동", "100", base="2020-12-15"),
            row("2020-04", "제주시", "연동", "100", base="2021-10-07"),
        ])
        got = build_area_series([path], BIZ, ["제주시 연동"])
        self.assertEqual(got["제주시 연동"].months["202004"], Decimal("100"))

    def test_sums_all_segments_and_excludes_other_biz(self):
        path = self.write("m_21.csv", [
            row("2021-01", "제주시", "연동", "100", user="내국인", tour="개별"),
            row("2021-01", "제주시", "연동", "20", user="내국인", tour=""),      # 관광구분 빈 칸
            row("2021-01", "제주시", "연동", "30", user="법인", tour="", age=""),  # 법인은 연령대 빈 칸
            row("2021-01", "제주시", "연동", "5", user="중국", tour="단체", sex="알수없음"),
            row("2021-01", "제주시", "연동", "999", biz=OTHER_BIZ),             # 다른 업종
        ])
        got = build_area_series([path], BIZ, ["제주시 연동"])
        self.assertEqual(got["제주시 연동"].months, {"202101": Decimal("155")})
        self.assertEqual(got["제주시 연동"].biz_nm, "한식 음식점업")

    def test_blank_amount_makes_month_uncertain_not_zero(self):
        path = self.write("m_21.csv", [
            row("2021-01", "제주시", "연동", "100"),
            row("2021-01", "제주시", "연동", "", user="법인"),
        ])
        got = build_area_series([path], BIZ, ["제주시 연동"])
        self.assertIsNone(got["제주시 연동"].months["202101"])

    def test_month_without_rows_is_absent_not_zero(self):
        path = self.write("m_21.csv", [
            row("2021-01", "제주시", "연동", "100"),
            row("2021-02", "제주시", "노형동", "100"),  # 연동은 2월 행 없음
        ])
        got = build_area_series([path], BIZ, ["제주시 연동"])
        self.assertNotIn("202102", got["제주시 연동"].months)

    def test_subtotal_value_stops(self):
        path = self.write("m_21.csv", [row("2021-01", "제주시", "연동", "100", sex="전체")])
        with self.assertRaises(errors.EngineError) as caught:
            build_area_series([path], BIZ, ["제주시 연동"])
        self.assertEqual(caught.exception.code, errors.MASHUP_SUBTOTAL_FOUND)
        self.assertEqual(caught.exception.line, 2)

    def test_file_with_two_extra_columns_reads(self):
        p17 = self.write("m_17.csv", [row("2017-01", "제주시", "연동", "10", base="2020-12-15")], HEADER_16)
        p18 = self.write("m_18.csv", [row("2018-01", "제주시", "연동", "20", base="2020-12-15")])
        got = build_area_series([p17, p18], BIZ, ["제주시 연동"])
        self.assertEqual(got["제주시 연동"].months, {"201701": Decimal("10"), "201801": Decimal("20")})

    def test_unknown_area_gives_empty_series(self):
        path = self.write("m_21.csv", [row("2021-01", "제주시", "연동", "100")])
        got = build_area_series([path], BIZ, ["연동"])  # 시도명 빠짐
        self.assertEqual(got["연동"].months, {})

    def test_prepare_hub_output_feeds_diagnose(self):
        # 가짜 지역값(기대값_BE-003의 지역 열)을 매쉬업 모양으로 쪼개 넣고, E7 → diagnose()까지.
        area_values = {
            "2020-12": 400000000, "2021-01": 380000000, "2021-02": 420000000,
            "2021-03": 410000000, "2021-04": 390000000, "2021-05": 460000000,
        }
        rows = []
        for ym, total in area_values.items():
            base = "2021-07-26"
            rows.append(row(ym, "제주시", "연동", str(total - 1000), base=base))
            rows.append(row(ym, "제주시", "연동", "1000", user="법인", tour="", age="", base=base))
        self.write("가짜_매쉬업결과_21.csv", rows)  # prepare_hub가 찾는 이름 규칙(*매쉬업결과_*.csv)
        out = self.dir / "out" / "area.csv"

        with redirect_stdout(io.StringIO()) as printed:
            code = prepare_hub_main(
                ["--biz", BIZ, "--area", "제주시 연동", "--out", str(out), "--raw-dir", str(self.dir)]
            )
        self.assertEqual(code, 0)
        self.assertIn("빠진 달 없음", printed.getvalue())
        self.assertNotIn("400000000", printed.getvalue())  # 화면에 금액 없음

        result = diagnose(OWNER_NORMAL, out, "제주시 연동", BIZ, "card", is_sample=True)
        self.assertEqual(result.area_change_pct, Decimal("5.0"))
        self.assertEqual(result.gap_pp, Decimal("-15.0"))
        self.assertEqual(result.sources[0]["source"], "hub_mashup")
        self.assertEqual(result.sources[0]["name"], "제주데이터허브 매쉬업")  # 화면용 이름


if __name__ == "__main__":
    unittest.main()
