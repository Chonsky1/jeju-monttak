"""데이터 보강 재실행 테스트 (1단계 B2: switch_source).

실행 (레포 루트에서): python -m unittest discover -s backend/tests -t .
"""

import unittest

from backend.agent import session as S
from backend.tests.agent_helpers import AREA, OWNER_MISSING_APR, OWNER_NORMAL, FakeAdapter, answer_all, config


class SwitchSourceTest(unittest.TestCase):
    def setUp(self):
        self.cfg = config()
        self.s, _ = answer_all(self.cfg)
        held = S.run(self.s, OWNER_MISSING_APR, AREA, True, self.cfg)
        self.assertEqual(held.kind, "hold")
        # 제안 목록은 B4(explain_hold)가 채울 자리. 여기서는 직접 넣는다
        self.s.pending["switch_sources"] = ["sample"]

    def test_switch_source_reruns_with_same_answers(self):
        before = dict(self.s.slots)
        r = S.rerun(self.s, {"kind": "switch_source", "source": "sample"}, self.cfg, OWNER_NORMAL, AREA, True)
        self.assertEqual(r.kind, "result")
        self.assertEqual(self.s.slots, before)
        self.assertEqual(self.s.area_source, "sample")
        self.assertIn({"step": "rerun", "change": "switch_source", "source": "sample"}, self.s.trace)

    def test_source_not_offered_is_refused(self):
        with self.assertRaises(ValueError):
            S.rerun(self.s, {"kind": "switch_source", "source": "hub_gender"}, self.cfg, OWNER_NORMAL, AREA, True)
        self.assertIsNone(self.s.area_source)

    def test_nothing_offered_is_refused(self):
        self.s.pending.pop("switch_sources")
        with self.assertRaises(ValueError):
            S.rerun(self.s, {"kind": "switch_source", "source": "sample"}, self.cfg, OWNER_NORMAL, AREA, True)

    def test_area_path_required(self):
        with self.assertRaises(ValueError):
            S.rerun(self.s, {"kind": "switch_source", "source": "sample"}, self.cfg, OWNER_NORMAL, None, True)
        self.assertIsNone(self.s.area_source)

    def test_unknown_kind_still_refused(self):
        with self.assertRaises(ValueError):
            S.rerun(self.s, {"kind": "other"}, self.cfg, OWNER_NORMAL, AREA, True)

    def test_old_session_dict_without_area_source_loads(self):
        # web이 이 변경 전에 저장한 session.json에도 area_source 칸이 없다
        data = self.s.to_dict()
        data.pop("area_source")
        self.assertIsNone(S.AgentSession.from_dict(data).area_source)


class SwitchSourceLocalOnlyTest(unittest.TestCase):
    def test_switch_source_makes_no_llm_call(self):
        adapter = FakeAdapter()
        cfg = config(adapter)
        s, _ = answer_all(cfg)
        sent = len(adapter.requests)
        S.run(s, OWNER_MISSING_APR, AREA, True, cfg)
        s.pending["switch_sources"] = ["sample"]
        S.rerun(s, {"kind": "switch_source", "source": "sample"}, cfg, OWNER_NORMAL, AREA, True)
        self.assertGreater(sent, 0)  # 어댑터가 실제로 켜져 있었음
        self.assertEqual(len(adapter.requests), sent)


if __name__ == "__main__":
    unittest.main()
