"""삭제 검증: '끝내기'와 서버 시작 전 청소(clear_work)가 작업 데이터를 실제로 지우는지 (D11).

실행: 레포 루트에서 `python manage.py test backend.tests`
"""
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path

if "DJANGO_SETTINGS_MODULE" not in os.environ:
    raise unittest.SkipTest("Django 테스트는 `python manage.py test backend.tests`로 실행")

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from backend.web.cleanup import delete_run

SAMPLE = Path(settings.BASE_DIR) / "backend" / "data" / "sample_owner_normal.csv"


class CleanupTest(TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        self.runs_dir = base / "runs"
        self.tmp_dir = base / "upload_tmp"
        self.runs_dir.mkdir()
        self.tmp_dir.mkdir()
        override = override_settings(RUNS_DIR=self.runs_dir, FILE_UPLOAD_TEMP_DIR=self.tmp_dir)
        override.enable()
        self.addCleanup(override.disable)

    def diagnose_once(self):
        data = {"area": "샘플동", "biz_cd": "S00000", "owner_amount_kind": "card",
                "owner_file": SimpleUploadedFile("a.csv", SAMPLE.read_bytes())}
        return self.client.post("/api/diagnose", data).json()["run_id"]

    # ── 끝내기 ──

    def test_end_deletes_all_runs_of_this_session(self):
        first, second = self.diagnose_once(), self.diagnose_once()
        self.assertTrue((self.runs_dir / first).is_dir())
        self.assertTrue((self.runs_dir / second).is_dir())

        response = self.client.post("/api/end")
        self.assertEqual(response.json(), {"deleted_runs": 2})
        self.assertEqual(list(self.runs_dir.iterdir()), [])
        self.assertNotIn("run_ids", self.client.session)
        self.assertEqual(Session.objects.count(), 0)

    def test_end_does_not_touch_other_sessions_runs(self):
        other_run = self.runs_dir / ("b" * 32)
        other_run.mkdir()
        self.diagnose_once()
        self.client.post("/api/end")
        self.assertTrue(other_run.is_dir())

    def test_end_without_runs(self):
        self.assertEqual(self.client.post("/api/end").json(), {"deleted_runs": 0})

    def test_end_requires_post(self):
        self.assertEqual(self.client.get("/api/end").status_code, 405)

    def test_delete_run_rejects_strange_ids(self):
        outside = self.runs_dir.parent / "keep"
        outside.mkdir()
        for bad in ("../keep", "..", "", None, "A" * 32, "a" * 31):
            self.assertFalse(delete_run(bad))
        self.assertTrue(outside.is_dir())

    # ── 서버 시작 전 청소 ──

    def test_clear_work_deletes_runs_tmp_and_sessions(self):
        self.diagnose_once()
        (self.runs_dir / ("c" * 32)).mkdir()
        (self.tmp_dir / "upload_leftover.part").write_bytes(b"x")
        self.assertEqual(Session.objects.count(), 1)

        out = io.StringIO()
        call_command("clear_work", stdout=out)

        self.assertEqual(list(self.runs_dir.iterdir()), [])
        self.assertEqual(list(self.tmp_dir.iterdir()), [])
        self.assertEqual(Session.objects.count(), 0)
        self.assertIn("실행 폴더 2개", out.getvalue())
        # 폴더 자체는 남아 다음 실행에 바로 쓸 수 있다
        self.assertTrue(self.runs_dir.is_dir())
