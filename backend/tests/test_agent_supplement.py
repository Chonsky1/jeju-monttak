"""데이터 보강 재실행 테스트 (1단계 B2: switch_source, B5: 재판정 상한).

실행 (레포 루트에서): python -m unittest discover -s backend/tests -t .
"""

import tempfile
import unittest
from pathlib import Path

from backend.agent import session as S
from backend.agent import report_text, slots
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

    def test_same_source_as_current_is_refused(self):
        # 바꾼 자료로도 보류가 난 뒤, 같은 자료로 다시 바꾸려는 요청
        held = S.rerun(self.s, {"kind": "switch_source", "source": "sample"}, self.cfg, OWNER_MISSING_APR, AREA, True)
        self.assertEqual(held.kind, "hold")
        holds, trace_len = self.s.holds, len(self.s.trace)
        with self.assertRaises(ValueError):
            S.rerun(self.s, {"kind": "switch_source", "source": "sample"}, self.cfg, OWNER_NORMAL, AREA, True)
        self.assertEqual((self.s.holds, len(self.s.trace), self.s.area_source), (holds, trace_len, "sample"))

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


class RerunLimitTest(unittest.TestCase):
    """B5: 보류 뒤 재판정은 MAX_RERUNS(2)번까지. 세 번째 보류가 최종 보류다."""

    def setUp(self):
        self.cfg = config()
        self.s, _ = answer_all(self.cfg)

    def _hold(self):
        return S.rerun(self.s, {"kind": "reupload"}, self.cfg, OWNER_MISSING_APR, AREA, True)

    def test_limit_is_two_and_separate_from_max_asks(self):
        self.assertEqual(S.MAX_RERUNS, 2)
        self.assertEqual(slots.load("fallback/supplement.json")["max_reruns"], S.MAX_RERUNS)
        self.assertEqual(slots.load("fallback/questions.json")["max_asks"], 2)  # 값만 같고 설정은 따로

    def test_third_hold_is_final_without_guide(self):
        first = S.run(self.s, OWNER_MISSING_APR, AREA, True, self.cfg)
        self.assertEqual((first.kind, first.reruns_left), ("hold", 2))
        self.assertTrue(first.hold_guide)
        self.assertEqual(first.sentences, [])  # 최종 보류 전에는 문장 없이 안내만
        second = self._hold()
        self.assertEqual((second.reruns_left, bool(second.hold_guide)), (1, True))
        final = self._hold()
        self.assertEqual((final.kind, final.reruns_left, final.hold_guide), ("hold", 0, []))
        c = final.comparison
        self.assertEqual((c["my_change_pct"], c["area_change_pct"], c["gap_pp"]), (None, None, None))
        self.assertIn({"step": "final_hold"}, self.s.trace)
        codes = [r["code"] for r in c["hold_reasons"]]
        self.assertEqual(final.sentences, report_text.final_hold(codes))
        self.assertTrue(final.sentences[0].startswith("이번에는 비교하지 않았어요. 이유: "))
        self.assertTrue(final.sentences[1].startswith("다음 자료가 있으면 비교할 수 있어요: "))

    def test_no_run_after_final_hold(self):
        S.run(self.s, OWNER_MISSING_APR, AREA, True, self.cfg)
        self._hold()
        self._hold()
        with self.assertRaises(ValueError):
            S.rerun(self.s, {"kind": "reupload"}, self.cfg, OWNER_NORMAL, AREA, True)
        self.s.pending["switch_sources"] = ["sample"]
        with self.assertRaises(ValueError):
            S.rerun(self.s, {"kind": "switch_source", "source": "sample"}, self.cfg, OWNER_NORMAL, AREA, True)
        self.assertIsNone(self.s.area_source)  # 거절 전에 상태가 바뀌지 않음
        with self.assertRaises(ValueError):
            S.rerun(self.s, {"kind": "reask", "question_id": "q_area"}, self.cfg)

    def test_result_after_two_holds_still_allowed(self):
        S.run(self.s, OWNER_MISSING_APR, AREA, True, self.cfg)
        self._hold()
        r = S.rerun(self.s, {"kind": "reupload"}, self.cfg, OWNER_NORMAL, AREA, True)
        self.assertEqual(r.kind, "result")
        self.assertIsNone(r.reruns_left)

    def test_file_error_does_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "owner.csv"
            bad.write_text("month,sales\n202101,1\n", encoding="utf-8")
            err = S.run(self.s, str(bad), AREA, True, self.cfg)
        self.assertEqual(err.kind, "error")
        self.assertEqual(self.s.holds, 0)

    def test_final_hold_makes_no_llm_call(self):
        adapter = FakeAdapter()
        cfg = config(adapter)
        s, _ = answer_all(cfg)
        sent = len(adapter.requests)
        S.run(s, OWNER_MISSING_APR, AREA, True, cfg)
        for _ in range(2):
            S.rerun(s, {"kind": "reupload"}, cfg, OWNER_MISSING_APR, AREA, True)
        self.assertGreater(sent, 0)
        self.assertEqual(len(adapter.requests), sent)

    def test_old_session_dict_without_holds_loads(self):
        data = self.s.to_dict()
        data.pop("holds")
        self.assertEqual(S.AgentSession.from_dict(data).holds, 0)


class FinalHoldTextTest(unittest.TestCase):
    """B6: 최종 보류 문장과 자료를 바꿨을 때의 한계 문장."""

    def setUp(self):
        self.table = slots.load("fallback/supplement.json")

    def test_uses_table_text_only(self):
        rule = self.table["rules"]["INSUFFICIENT_COMMON_MONTHS"]
        self.assertEqual(report_text.final_hold(["INSUFFICIENT_COMMON_MONTHS"]), [
            f"이번에는 비교하지 않았어요. 이유: {rule['headline']}",
            f"다음 자료가 있으면 비교할 수 있어요: {rule['need']}",
        ])

    def test_several_codes_joined_once_each(self):
        out = report_text.final_hold(["TOTAL_UNCERTAIN", "AREA_BOUNDARY_MISMATCH", "TOTAL_UNCERTAIN"])
        self.assertEqual(len(out), 2)
        self.assertEqual(out[1].count(self.table["rules"]["TOTAL_UNCERTAIN"]["need"]), 1)
        self.assertIn(self.table["rules"]["AREA_BOUNDARY_MISMATCH"]["need"], out[1])

    def test_unknown_code_gives_plain_sentence(self):
        self.assertEqual(report_text.final_hold(["NOT_A_CODE"]), [self.table["final_hold"]["plain"]])
        self.assertEqual(report_text.final_hold([]), [self.table["final_hold"]["plain"]])

    def test_no_banned_phrases_for_every_code(self):
        for code in self.table["rules"]:
            for line in report_text.final_hold([code]):
                self.assertFalse(report_text.has_banned(line), (code, line))

    def test_switch_limits(self):
        lim = self.table["switch_limits"]
        self.assertEqual(report_text.switch_limits(), [])
        self.assertEqual(report_text.switch_limits(area_wider=True), [lim["area_wider"]])
        self.assertEqual(report_text.switch_limits(True, True), [lim["area_wider"], lim["biz_wider"]])
        for line in report_text.switch_limits(True, True):
            self.assertFalse(report_text.has_banned(line))
            self.assertIn("참고로만", line)


if __name__ == "__main__":
    unittest.main()
