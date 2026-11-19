""".env 읽기 테스트: 외부 AI 설정만 읽고, 키가 어디에도 새지 않는지. 실행: `python manage.py test backend.tests`"""
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if "DJANGO_SETTINGS_MODULE" not in os.environ:
    raise unittest.SkipTest("Django 테스트는 `python manage.py test backend.tests`로 실행")

from django.test import TestCase

from backend.web.settings import load_env_file

FAKE_KEY = "fake-key-for-test-only-123"
ROOT = Path(__file__).resolve().parents[2]


class LoadEnvFileTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.env_file = self.dir / ".env"

    def load(self, text, environ=None):
        self.env_file.write_text(text, encoding="utf-8")
        environ = {} if environ is None else environ
        load_env_file(self.env_file, environ)
        return environ

    def test_reads_external_ai_lines(self):
        env = self.load('# 설명 줄\nEXTERNAL_AI_API_KEY=abc\nEXTERNAL_AI_MODEL = "m1"\n\nEXTERNAL_AI_TIMEOUT_SEC=5\n')
        self.assertEqual(env, {"EXTERNAL_AI_API_KEY": "abc", "EXTERNAL_AI_MODEL": "m1", "EXTERNAL_AI_TIMEOUT_SEC": "5"})

    def test_existing_environment_wins(self):
        env = self.load("EXTERNAL_AI_MODEL=from-file\n", {"EXTERNAL_AI_MODEL": "from-os"})
        self.assertEqual(env["EXTERNAL_AI_MODEL"], "from-os")

    def test_other_names_are_ignored(self):
        env = self.load("JEJU_DEV=1\nJEJU_SECRET_KEY=x\nDJANGO_SETTINGS_MODULE=evil\nEXTERNAL_AI_MODEL=m\n")
        self.assertEqual(env, {"EXTERNAL_AI_MODEL": "m"})

    def test_missing_or_broken_file_is_quiet(self):
        environ = {}
        load_env_file(self.dir / "없는파일", environ)
        self.env_file.write_bytes(b"\xff\xfe\x00broken")
        load_env_file(self.env_file, environ)
        self.assertEqual(environ, {})


class KeyDoesNotLeakTest(TestCase):
    def test_key_only_used_in_llm_and_config(self):
        """api_key를 쓰는 소스 파일은 agent/llm.py와 agent/config.py뿐이다(그 밖은 키를 만지지 않는다)."""
        allowed = {"backend/agent/llm.py", "backend/agent/config.py"}
        users = {p.relative_to(ROOT).as_posix() for p in (ROOT / "backend").rglob("*.py")
                 if "tests" not in p.parts and "api_key" in p.read_text(encoding="utf-8")}
        self.assertEqual(users - allowed, set())

    def test_key_not_in_responses_or_session_file(self):
        """키가 환경에 있어도 응답·실행 폴더 파일에 나오지 않는다. 모델을 비워 외부 호출은 일어나지 않는다."""
        runs = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, runs, ignore_errors=True)
        with mock.patch.dict(os.environ, {"EXTERNAL_AI_API_KEY": FAKE_KEY, "EXTERNAL_AI_MODEL": ""}):
            with self.settings(RUNS_DIR=runs):
                body = self.client.post("/api/agent/start", {"sample": "1"}).json()
                run_id, step = body["run_id"], body["step"]
                answers = {"q_area": "샘플동", "q_biz": "S00000", "q_purpose": "area_vs_me",
                           "q_amount_kind": "card", "q_changes": "none"}
                texts = [str(body)]
                while step["kind"] == "question":
                    body = self.client.post("/api/agent/answer", {
                        "run_id": run_id, "question_id": step["question_id"], "value": answers[step["question_id"]]}).json()
                    step = body["step"]
                    texts.append(str(body))
                texts.append(self.client.post("/api/agent/run", {"run_id": run_id, "sample": "normal"}).content.decode("utf-8"))
                texts.extend(f.read_text(encoding="utf-8") for f in (runs / run_id).iterdir())
        self.assertFalse(any(FAKE_KEY in t for t in texts))
