"""외부 AI 요청 상자·보내기 전 검사 테스트 (G5-1, G6, BE-017)."""

import dataclasses
import unittest

from backend.agent import guard, request, slots
from backend.engine.contracts import ComparisonResult
from backend.tests.agent_helpers import SECRET, answer_all, config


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


if __name__ == "__main__":
    unittest.main()
