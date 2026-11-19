"""서버 ↔ Agent 연결 테스트: /api/agent/start·answer·run·rerun. 실행: `python manage.py test backend.tests`"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if "DJANGO_SETTINGS_MODULE" not in os.environ:
    raise unittest.SkipTest("Django 테스트는 `python manage.py test backend.tests`로 실행")

from django.test import Client, TestCase, override_settings

from backend.web import views
from backend.web.models import AppSetting

BASE = "/api/agent/"
FULL = {"q_area": "샘플동", "q_biz": "S00000", "q_purpose": "area_vs_me", "q_amount_kind": "card", "q_changes": "none"}
TREND = {**FULL, "q_purpose": "trend_only"}


class AgentApiTest(TestCase):
    def setUp(self):
        # 내 PC의 .env에 진짜 키가 있어도 테스트가 외부 AI를 부르지 않게 한다
        patcher = mock.patch.dict(os.environ, {"EXTERNAL_AI_API_KEY": ""})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.runs_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.runs_dir, ignore_errors=True)
        override = override_settings(RUNS_DIR=self.runs_dir)
        override.enable()
        self.addCleanup(override.disable)

    def post(self, name, data=None, client=None):
        return (client or self.client).post(BASE + name, data or {})

    def ask_all(self, answers, client=None):
        """질문이 끝날 때까지 답을 보낸다. (run_id, 마지막 step)"""
        body = self.post("start", {"sample": "1"}, client).json()
        run_id, step = body["run_id"], body["step"]
        for _ in range(10):
            if step["kind"] != "question":
                break
            body = self.post("answer", {"run_id": run_id, "question_id": step["question_id"],
                                        "value": answers[step["question_id"]]}, client).json()
            step = body["step"]
        return run_id, step

    # ── 정상·보류 (11/16 통합 기준을 Agent 경로로) ──

    def test_full_flow_comparable(self):
        run_id, step = self.ask_all(FULL)
        self.assertEqual(step["kind"], "ready")
        body = self.post("run", {"run_id": run_id, "sample": "normal"}).json()
        result = body["result"]
        self.assertEqual(result["kind"], "result")
        self.assertEqual(result["comparison"]["status"], "comparable")
        self.assertEqual(result["comparison"]["gap_pp"], -15.0)
        self.assertIn("샘플 기능 검증 데이터입니다.", result["comparison"]["limits"])
        self.assertTrue(result["sentences"])

    def test_hold_then_reupload(self):
        run_id, _ = self.ask_all(FULL)
        held = self.post("run", {"run_id": run_id, "sample": "missing_apr"}).json()["result"]
        self.assertEqual(held["kind"], "hold")
        self.assertEqual(held["comparison"]["hold_reasons"][0]["code"], "INSUFFICIENT_COMMON_MONTHS")
        self.assertTrue(held["hold_guide"])
        self.assertIsNone(held["comparison"]["gap_pp"])
        # 고쳐서 다시 올리면 진단부터 다시 돈다
        again = self.post("rerun", {"run_id": run_id, "kind": "reupload", "sample": "normal"}).json()["result"]
        self.assertEqual(again["comparison"]["status"], "comparable")

    def test_reask_returns_question(self):
        run_id, _ = self.ask_all(FULL)
        body = self.post("rerun", {"run_id": run_id, "kind": "reask", "question_id": "q_amount_kind"}).json()
        self.assertEqual(body["step"]["kind"], "question")
        self.assertEqual(body["step"]["question_id"], "q_amount_kind")

    def test_trend_needs_no_file(self):
        run_id, step = self.ask_all(TREND)
        self.assertEqual(step["kind"], "ready")
        result = self.post("run", {"run_id": run_id}).json()["result"]
        self.assertEqual(result["comparison"]["status"], "reference_only")
        self.assertEqual(result["comparison"]["area_change_pct"], 5.0)
        self.assertIsNone(result["comparison"]["my_change_pct"])

    def test_diagnosis_without_file_is_no_file(self):
        run_id, _ = self.ask_all(FULL)
        response = self.post("run", {"run_id": run_id})
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (400, "NO_FILE"))

    def test_not_listed_area_ends_as_hold_without_files(self):
        """'목록에 없어요'를 고르면 파일이 없어도 Agent의 보류 안내가 나온다(AREA_DATA_NOT_READY가 아님)."""
        body = self.post("start", {"sample": "1"}).json()
        run_id, step = body["run_id"], body["step"]
        answers = {**FULL, "q_area": step["extra_choice"]["value"]}
        for _ in range(10):
            if step["kind"] != "question":
                break
            step = self.post("answer", {"run_id": run_id, "question_id": step["question_id"],
                                        "value": answers[step["question_id"]]}).json()["step"]
        result = self.post("run", {"run_id": run_id}).json()["result"]
        self.assertEqual(result["kind"], "hold")
        self.assertEqual(result["comparison"]["hold_reasons"][0]["code"], "AREA_BOUNDARY_MISMATCH")
        self.assertTrue(result["hold_guide"])

    def test_hold_now_runs_without_file(self):
        """SH-023: 보류가 되는 답을 고르면 바로 ready(hold_now)이고 run은 파일 없이 200 보류."""
        for qid, value, code in (("q_area", "not_listed", "AREA_BOUNDARY_MISMATCH"),
                                 ("q_changes", "opened", "STATUS_OR_CHANNEL_CHANGE")):
            run_id, step = self.ask_all({**FULL, qid: value})
            self.assertEqual((step["kind"], step["hold_now"]), ("ready", True))
            response = self.post("run", {"run_id": run_id})
            self.assertEqual(response.status_code, 200)
            result = response.json()["result"]
            self.assertEqual((result["kind"], result["comparison"]["hold_reasons"][0]["code"]), ("hold", code))
            self.assertIn("reruns_left", result)

    def test_normal_flow_is_not_hold_now(self):
        _, step = self.ask_all(FULL)
        self.assertFalse(step["hold_now"])

    def test_duplicate_month_error_has_line(self):
        """SH-024: 같은 달이 두 줄이면 오류 코드와 줄 번호가 결과에 담긴다."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        run_id, _ = self.ask_all(FULL)
        csv = "ym,amount\n202101,100\n202102,100\n202102,200\n".encode("utf-8")
        result = self.post("run", {"run_id": run_id, "owner_file": SimpleUploadedFile("a.csv", csv)}).json()["result"]
        self.assertEqual((result["kind"], result["error_code"]), ("error", "DUPLICATE_MONTH"))
        self.assertIsInstance(result["error_line"], int)

    # ── 입력 검사 ──

    def test_bad_answers(self):
        body = self.post("start", {"sample": "1"}).json()
        run_id = body["run_id"]
        bad = self.post("answer", {"run_id": run_id, "question_id": body["step"]["question_id"], "value": "없는값"})
        self.assertEqual((bad.status_code, bad.json()["error"]["code"]), (400, "BAD_CHOICE"))
        wrong_q = self.post("answer", {"run_id": run_id, "question_id": "q_changes", "value": "none"})
        self.assertEqual(wrong_q.status_code, 400)

    def test_switch_source_not_supported_yet(self):
        run_id, _ = self.ask_all(FULL)
        response = self.post("rerun", {"run_id": run_id, "kind": "switch_source", "source": "x"})
        self.assertEqual(response.json()["error"]["code"], "UNSUPPORTED")

    def test_get_is_not_allowed(self):
        for name in ("start", "answer", "run", "rerun"):
            self.assertEqual(self.client.get(BASE + name).status_code, 405)

    def test_csrf_is_required(self):
        strict = Client(enforce_csrf_checks=True)
        self.assertEqual(strict.post(BASE + "start", {}).status_code, 403)

    # ── 남의 실행 접근 막기 ──

    def test_other_sessions_run_is_refused(self):
        run_id, _ = self.ask_all(FULL)
        stranger = Client()
        response = self.post("run", {"run_id": run_id, "sample": "normal"}, stranger)
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (404, "NOT_YOUR_RUN"))

    def test_strange_run_ids_are_refused(self):
        for bad in ("", "../x", "a" * 32, "A" * 32):
            response = self.post("run", {"run_id": bad, "sample": "normal"})
            self.assertEqual(response.status_code, 404, bad)

    # ── 삭제·외부 AI 스위치 ──

    def test_end_deletes_session_file(self):
        run_id, _ = self.ask_all(FULL)
        self.assertTrue((self.runs_dir / run_id / "session.json").exists())
        self.client.post("/api/end")
        self.assertFalse((self.runs_dir / run_id).exists())

    def test_session_file_has_no_owner_values(self):
        run_id, _ = self.ask_all(FULL)
        self.post("run", {"run_id": run_id, "sample": "normal"})
        text = (self.runs_dir / run_id / "session.json").read_text(encoding="utf-8")
        self.assertNotIn("11000000", text)  # 사장님 매출 값이 세션 파일에 없다

    def test_external_ai_needs_both_switches(self):
        env = {"EXTERNAL_AI_API_KEY": "test-key", "EXTERNAL_AI_MODEL": "m"}
        with mock.patch.dict(os.environ, env):
            self.assertTrue(views._agent_config(False).ai_on)  # 둘 다 켜짐
            setting = AppSetting.load()
            setting.external_ai_enabled = False
            setting.save()
            self.assertFalse(views._agent_config(False).ai_on)  # 운영자가 끄면 꺼짐
