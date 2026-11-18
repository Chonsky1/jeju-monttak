"""외부 AI 요청 상자·보내기 전 검사 테스트 (G5-1, G6, BE-019)."""

import ast
import dataclasses
import inspect
import unittest

from backend.agent import guard, request, slots
from backend.agent import run as run_mod
from backend.agent import session as S
from backend.engine.contracts import ComparisonResult
from backend.tests.agent_helpers import AREA, OWNER_MISSING_APR, OWNER_NORMAL, SECRET, FakeAdapter, answer_all, config


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.session, _ = answer_all(config())
        self.req = request.build(self.session, "plan")
        self.prompt = slots.load_text("prompts/plan.txt")

    def check(self, req, body=None):
        guard.check_outgoing(req, guard.compose(self.prompt, req) if body is None else body, self.prompt)

    def test_valid_request_passes(self):
        self.check(self.req)
        self.assertEqual(self.req.biz_cd, "S00000")

    def test_only_from_session(self):
        for bad in ({"area": "샘플동"}, ComparisonResult(status="hold"), "plan"):
            with self.assertRaises(TypeError):
                request.build(bad, "plan")

    def test_bad_biz_cd_blocked(self):
        for code in ("12345", "S0000", "Z99999"):
            with self.assertRaises(guard.OutgoingBlocked) as cm:
                self.check(dataclasses.replace(self.req, biz_cd=code))
            self.assertEqual(cm.exception.item, "biz_cd")

    def test_area_outside_dictionary_blocked(self):
        with self.assertRaises(guard.OutgoingBlocked):
            self.check(dataclasses.replace(self.req, area=SECRET))

    def test_extra_text_in_body_blocked(self):
        body = guard.compose(self.prompt, self.req) + "\n매출 1,200만 원"
        with self.assertRaises(guard.OutgoingBlocked) as cm:
            self.check(self.req, body)
        self.assertEqual(cm.exception.item, "body")

    def test_extra_key_blocked(self):
        @dataclasses.dataclass(frozen=True)
        class Bigger(request.AllowedRequest):
            note: str = ""

        with self.assertRaises(guard.OutgoingBlocked):
            self.check(Bigger(**dataclasses.asdict(self.req)))

    def test_secret_prompt_blocked(self):
        prompt = self.prompt + SECRET
        with self.assertRaises(guard.OutgoingBlocked) as cm:
            guard.check_outgoing(self.req, guard.compose(prompt, self.req), prompt)
        self.assertEqual(cm.exception.item, "test_secret")

    def test_hold_slot_not_sent(self):
        s = self.session
        s.slot_state["area"], s.hold_codes["area"] = slots.HOLD, "AREA_BOUNDARY_MISMATCH"
        self.assertIsNone(request.build(s, "plan").area)
        self.assertNotIn("AREA_BOUNDARY_MISMATCH", request.build(s, "plan").to_json())


class HoldPathLocalOnlyTest(unittest.TestCase):
    """보류 안내·보강 문구(fallback/supplement.json)는 로컬 고정 문구다. 외부 AI로 가지 않는다(데이터 보강 B1 주의사항 해소)."""

    def test_run_module_does_not_import_llm(self):
        tree = ast.parse(inspect.getsource(run_mod))
        names = [a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names]
        self.assertNotIn("llm", names)

    def test_hold_and_reupload_rerun_make_no_llm_call(self):
        adapter = FakeAdapter()
        cfg = config(adapter)
        s, _ = answer_all(cfg)
        sent = len(adapter.requests)  # 되물음·계획 단계 호출은 여기까지
        held = S.run(s, OWNER_MISSING_APR, AREA, True, cfg)
        self.assertEqual(held.kind, "hold")
        S.rerun(s, {"kind": "reupload"}, cfg, OWNER_NORMAL, AREA, True)
        self.assertEqual(len(adapter.requests), sent)


if __name__ == "__main__":
    unittest.main()
