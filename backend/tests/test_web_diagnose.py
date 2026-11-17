"""POST /api/diagnose 테스트. 기대값은 backend/tests/기대값_BE-003.md의 손 계산.

실행: 레포 루트에서 `python manage.py test backend.tests`
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if "DJANGO_SETTINGS_MODULE" not in os.environ:
    raise unittest.SkipTest("Django 테스트는 `python manage.py test backend.tests`로 실행")

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

DATA_DIR = Path(settings.BASE_DIR) / "backend" / "data"
URL = "/api/diagnose"


def upload(path, name="내가게_매출.csv"):
    return SimpleUploadedFile(name, Path(path).read_bytes(), content_type="text/csv")


class DiagnoseApiTest(TestCase):
    def setUp(self):
        self.runs_dir = Path(tempfile.mkdtemp())
        override = override_settings(RUNS_DIR=self.runs_dir)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, self.runs_dir, ignore_errors=True)

    def post(self, owner_file, **fields):
        data = {"area": "샘플동", "biz_cd": "S00000", "owner_amount_kind": "card"}
        data.update(fields)
        if owner_file is not None:
            data["owner_file"] = owner_file
        return self.client.post(URL, data)

    def run_folders(self):
        return [p for p in self.runs_dir.iterdir() if p.is_dir()]

    # ── 정상 1건 + 보류 1건 (11/16 통합 기준) ──

    def test_normal_file_is_comparable(self):
        response = self.post(upload(DATA_DIR / "sample_owner_normal.csv"))
        self.assertEqual(response.status_code, 200)
        body = response.json()
        result = body["result"]
        self.assertEqual(result["status"], "comparable")
        self.assertEqual(result["my_change_pct"], -10.0)
        self.assertEqual(result["area_change_pct"], 5.0)
        self.assertEqual(result["gap_pp"], -15.0)
        self.assertIn("샘플 기능 검증 데이터입니다.", result["limits"])
        # 실행 ID 폴더에 owner.csv로 저장되고, 세션에는 실행 ID만 남는다
        self.assertTrue((self.runs_dir / body["run_id"] / "owner.csv").exists())
        self.assertEqual(self.client.session["run_ids"], [body["run_id"]])

    def test_missing_april_is_hold(self):
        response = self.post(upload(DATA_DIR / "sample_owner_missing_apr.csv"))
        self.assertEqual(response.status_code, 200)
        result = response.json()["result"]
        self.assertEqual(result["status"], "hold")
        self.assertEqual([r["code"] for r in result["hold_reasons"]], ["INSUFFICIENT_COMMON_MONTHS"])
        self.assertIsNone(result["my_change_pct"])
        self.assertIsNone(result["gap_pp"])

    def test_total_kind_is_reference_only(self):
        response = self.post(upload(DATA_DIR / "sample_owner_normal.csv"), owner_amount_kind="total")
        self.assertEqual(response.json()["result"]["status"], "reference_only")

    # ── 응답에 값·파일명이 새지 않음 ──

    def test_response_has_no_raw_values_or_filename(self):
        response = self.post(upload(DATA_DIR / "sample_owner_normal.csv", name="한라식당_매출.csv"))
        text = response.content.decode("utf-8")
        self.assertNotIn("11000000", text)  # 원본 월 매출
        self.assertNotIn("한라식당", text)  # 원래 파일명

    # ── 오류: 코드와 줄 번호만, 파일은 바로 지움 ──

    def test_engine_error_returns_code_and_deletes_file(self):
        bad = SimpleUploadedFile("x.csv", "month,sales\n202101,100\n".encode("utf-8"))
        response = self.post(bad)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "HEADER_MISMATCH")
        self.assertEqual(self.run_folders(), [])

    def test_bad_amount_reports_line_number_only(self):
        bad = SimpleUploadedFile("x.csv", "ym,amount\n202101,12a00\n".encode("utf-8"))
        response = self.post(bad)
        error = response.json()["error"]
        self.assertEqual(error, {"code": "BAD_AMOUNT", "line": 2})
        self.assertNotIn("12a00", response.content.decode("utf-8"))

    def test_input_checks(self):
        normal = DATA_DIR / "sample_owner_normal.csv"
        cases = [
            (self.post(None), "NO_FILE"),
            (self.post(upload(normal, name="매출.xlsx")), "NOT_CSV"),
            (self.post(upload(normal), owner_amount_kind="cash"), "BAD_CHOICE"),
            (self.post(upload(normal), area=""), "BAD_CHOICE"),
        ]
        for response, code in cases:
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(self.run_folders(), [])

    def test_too_large_file(self):
        big = SimpleUploadedFile("big.csv", b"ym,amount\n" + b"x" * (1024 * 1024))
        self.assertEqual(self.post(big).json()["error"]["code"], "FILE_TOO_LARGE")

    def test_real_area_without_hub_file(self):
        with mock.patch("backend.web.views.HUB_AREA_CSV", self.runs_dir / "없음.csv"):
            response = self.post(upload(DATA_DIR / "sample_owner_normal.csv"), area="제주시 연동", biz_cd="I56111")
        self.assertEqual(response.json()["error"]["code"], "AREA_DATA_NOT_READY")

    # ── 요청 방식·보안 ──

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(URL).status_code, 405)

    def test_post_without_csrf_token_is_rejected(self):
        strict = Client(enforce_csrf_checks=True)
        response = strict.post(URL, {"area": "샘플동", "biz_cd": "S00000", "owner_amount_kind": "card"})
        self.assertEqual(response.status_code, 403)

    # ── 샘플 경로: 파일 없이 sample 값만 (C 요청 11/17) ──

    def post_sample(self, sample, **fields):
        return self.client.post(URL, {"sample": sample, **fields})

    def test_sample_normal_without_file(self):
        response = self.post_sample("normal")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["result"]["status"], "comparable")
        self.assertEqual(body["result"]["gap_pp"], -15.0)
        self.assertIn("샘플 기능 검증 데이터입니다.", body["result"]["limits"])
        # 샘플도 실행 폴더에 복사되어 '끝내기' 삭제 경로가 같다
        self.assertTrue((self.runs_dir / body["run_id"] / "owner.csv").exists())

    def test_sample_missing_apr_is_hold(self):
        result = self.post_sample("missing_apr").json()["result"]
        self.assertEqual(result["status"], "hold")
        self.assertEqual([r["code"] for r in result["hold_reasons"]], ["INSUFFICIENT_COMMON_MONTHS"])

    def test_sample_total_kind(self):
        result = self.post_sample("normal", owner_amount_kind="total").json()["result"]
        self.assertEqual(result["status"], "reference_only")

    def test_sample_ignores_area_and_bad_value_rejected(self):
        self.assertEqual(self.post_sample("normal", area="제주시 연동").json()["result"]["status"], "comparable")
        response = self.post_sample("../secret")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "BAD_CHOICE")

    def test_source_name_is_for_screen(self):
        source = self.post_sample("normal").json()["result"]["sources"][0]
        self.assertEqual(source["name"], "샘플 동네 데이터")
        self.assertEqual(source["source"], "sample")
