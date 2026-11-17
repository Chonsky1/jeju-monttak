"""Django 서버(backend/web/) 테스트.

실행: 레포 루트에서 `python manage.py test backend.tests` (엔진 테스트도 함께 돈다)
`python -m unittest discover`로 돌리면 Django 설정이 없어서 이 파일만 건너뛴다.
"""
import os
import unittest
from pathlib import Path

if "DJANGO_SETTINGS_MODULE" not in os.environ:
    raise unittest.SkipTest("Django 테스트는 `python manage.py test backend.tests`로 실행")

from django.conf import settings
from django.test import SimpleTestCase


class SkeletonTest(SimpleTestCase):
    def test_index_page_opens(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "가게 건강검진")

    def test_safe_defaults(self):
        # 센터·심사 실행 경로의 기본값: DEBUG 꺼짐, 이 PC 안에서만 접속
        if os.environ.get("JEJU_DEV") != "1":
            self.assertFalse(settings.DEBUG)
        # 테스트 실행기는 가짜 주소 testserver를 잠깐 더하므로 그것만 빼고 비교한다
        hosts = set(settings.ALLOWED_HOSTS) - {"testserver"}
        self.assertEqual(hosts, {"127.0.0.1", "localhost"})
        self.assertNotIn("*", settings.ALLOWED_HOSTS)
        self.assertIn("django.middleware.csrf.CsrfViewMiddleware", settings.MIDDLEWARE)

    def test_runtime_files_are_git_ignored(self):
        # DB·실행 폴더·비밀키가 들어가는 runtime/은 레포 밖으로 나가면 안 된다
        # 테스트 중에는 DATABASES가 메모리 DB로 바뀌므로 DB_PATH를 본다
        runtime = settings.RUNTIME_DIR
        self.assertEqual(runtime.name, "runtime")
        for path in (settings.DB_PATH, settings.RUNS_DIR, settings.FILE_UPLOAD_TEMP_DIR):
            self.assertTrue(str(path).startswith(str(runtime)), path)

    def test_requirements_is_ascii(self):
        # Windows 기본 인코딩(cp949)에서도 pip install -r이 깨지지 않게 한글 주석을 두지 않는다(C 요청 11/17)
        path = Path(settings.BASE_DIR) / "requirements.txt"
        path.read_bytes().decode("ascii")
