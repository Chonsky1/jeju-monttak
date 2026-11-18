"""업종 대응표(BE-020) 테스트: 표 자체의 규칙, 이름 대조, 원본 대조 요약.

진짜 원본은 레포에 없으므로 같은 열로 만든 아주 작은 가짜 파일을 쓴다.
실행 (레포 루트에서): python -m unittest discover -s backend/tests -t .
"""

import csv
import json
import re
import tempfile
import unittest
from pathlib import Path

from backend.engine import biz_map

CODE = re.compile(r"^[A-Z][0-9]{5}$")  # agent guard의 업종코드 형식과 같다
AGENT_BIZ = Path(__file__).resolve().parent.parent / "agent" / "dictionaries" / "biz.json"


def _write(path, header, rows, encoding="utf-8-sig"):
    with open(path, "w", encoding=encoding, newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


class TableTest(unittest.TestCase):
    def test_42_unique_codes_in_guard_format(self):
        codes = [e["biz_cd"] for e in biz_map.entries()]
        self.assertEqual(len(codes), 42)
        self.assertEqual(len(set(codes)), 42)
        self.assertTrue(all(CODE.match(c) for c in codes))

    def test_bc_codes_do_not_collide(self):
        bc = [c["bc_cd"] for c in biz_map.bc_categories()]
        self.assertEqual(len(bc), 5)
        self.assertTrue(all(CODE.match(c) for c in bc))
        self.assertFalse(set(bc) & {e["biz_cd"] for e in biz_map.entries()})
        self.assertNotIn("S00000", bc)  # 샘플 업종코드

    def test_every_row_is_consistent(self):
        bc = {c["bc_cd"] for c in biz_map.bc_categories()}
        for e in biz_map.entries():
            with self.subTest(biz_cd=e["biz_cd"]):
                self.assertIn(e["basis"], ("official", "major_name", "ksic", "none"))
                self.assertEqual(e["bc_cd"] is None, e["basis"] == "none")
                if e["bc_cd"] is not None:
                    self.assertIn(e["bc_cd"], bc)
                # 확정은 플랫폼 공식 포함 목록에 이름이 있을 때만
                self.assertEqual(e["confirmed"], e["basis"] == "official")
                self.assertTrue(e.get("note"), "모든 줄에 근거(note)가 있어야 함")

    def test_member_counts(self):
        counts = {c["bc_nm"]: len(biz_map.members(c["bc_cd"])) for c in biz_map.bc_categories()}
        self.assertEqual(counts, {"음식점업": 9, "소매업": 15, "숙박업": 3, "예술스포츠여가업": 6, "기타서비스업": 5})
        self.assertEqual(len(biz_map.members(None)), 4)  # 운송업 4개

    def test_agent_dictionary_codes_are_mapped(self):
        with open(AGENT_BIZ, encoding="utf-8") as f:
            agent_codes = [b["biz_cd"] for b in json.load(f)["biz"] if not b.get("sample_only")]
        for code in agent_codes:
            with self.subTest(biz_cd=code):
                self.assertIsNotNone(biz_map.bc_of(code))


class LookupTest(unittest.TestCase):
    def test_names_from_gender_card(self):
        self.assertEqual(biz_map.code_of_name("피자 햄버거 샌드위치 및 유사 음식점업"), "I56192")
        self.assertEqual(biz_map.code_of_name("피자, 햄버거, 샌드위치 및 유사 음식점업"), "I56192")
        self.assertEqual(biz_map.code_of_name("기타음?식료품위주종합소매업"), "G47129")
        self.assertIsNone(biz_map.code_of_name("없는 업종"))

    def test_bc_of(self):
        self.assertEqual(biz_map.bc_of("I56111"), {"bc_cd": "I56000", "bc_nm": "음식점업", "confirmed": True})
        self.assertEqual(biz_map.bc_of("G47122")["bc_nm"], "소매업")
        self.assertEqual(biz_map.bc_of("I56220")["bc_nm"], "음식점업")  # 카페: 허브는 소매업, 공식 기준은 음식점업
        self.assertEqual(biz_map.bc_of("N75211")["bc_nm"], "예술스포츠여가업")  # 여행사
        self.assertEqual(biz_map.bc_of("L69110")["bc_nm"], "기타서비스업")  # 자동차 임대업
        self.assertFalse(biz_map.bc_of("R91249")["confirmed"])  # 갬블링: 공식 목록에 없음
        self.assertIsNone(biz_map.bc_of("H49231"))  # 택시: 운송업은 대응 없음
        self.assertIsNone(biz_map.bc_of("Z99999"))

    def test_bc_code_of_name(self):
        self.assertEqual(biz_map.bc_code_of_name("예술스포츠여가업"), "R91000")
        self.assertEqual(biz_map.bc_code_of_name(" 기타서비스업 "), "S96000")
        self.assertIsNone(biz_map.bc_code_of_name("운송업"))


class CheckTest(unittest.TestCase):
    def test_check_reports_names_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            hub, gender, bc = tmp / "hub.csv", tmp / "gender.csv", tmp / "bc.csv"
            _write(hub, ["년월", "업종코드", "업종명", "업종명 대분류", "이용금액"], [
                ["202105", "I56111", "한식 음식점업", "음식점업", "987654321"],
                ["202105", "I56220", "비알콜 음료점업", "소매업", "987654321"],
                ["202105", "X12345", "새 업종", "기타", "987654321"],
            ], encoding="cp949")
            _write(gender, ["base_year_month", "biz_nm", "use_amount"], [
                ["202105", "피자 햄버거 샌드위치 및 유사 음식점업", "987654321"],
                ["202105", "기타음?식료품위주종합소매업", "987654321"],
            ])
            _write(bc, ["기준연월", "업종명", "소비금액(원)"], [
                ["202609", "음식점업", "987654321"],
                ["202609", "운송업", "987654321"],
            ])
            lines = biz_map.check([hub], gender, bc)

        text = "\n".join(lines)
        self.assertIn("허브: 업종 3개, 표에 없음 ['X12345']", text)
        self.assertIn("성별 카드: 업종명 2개, 대응 안 됨 없음", text)
        self.assertIn("BC카드: 업종명 2개, 대응 안 됨 ['운송업']", text)
        self.assertNotIn("987654321", text)  # 금액은 내보내지 않는다


if __name__ == "__main__":
    unittest.main()
