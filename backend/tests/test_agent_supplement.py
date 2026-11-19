"""데이터 보강 재실행 테스트 (1단계 B2 switch_source, B3 흐름 보기, B4 보류 안내, B5 재판정 상한, B6 최종 보류 문장, B7 계획, B8 전송 경계, B11 외부 AI 독립).

실행 (레포 루트에서): python -m unittest discover -s backend/tests -t .
"""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.agent import session as S
from backend.agent import plan as plan_mod
from backend.agent import report_text, run, slots
from backend.engine.contracts import ComparisonResult, HoldReason
from backend.tests.agent_helpers import (
    AREA, OWNER_MISSING_APR, OWNER_NORMAL, SECRET, FakeAdapter, answer_all, config, http_500,
)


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
        self.assertEqual([(r["code"], r["side"]) for r in c["hold_reasons"]], [("INSUFFICIENT_COMMON_MONTHS", "owner")])
        self.assertEqual(final.sentences, report_text.final_hold(c["hold_reasons"]))
        self.assertIn("내 매출 파일에 빠진 달이 있어요.", final.sentences[0])  # 원인별 문장(SH-033)
        self.assertTrue(final.sentences[0].startswith("이번에는 비교하지 않았어요. 이유: "))
        self.assertTrue(final.sentences[1].startswith("비교하려면 다음이 필요해요: "))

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


class ExplainHoldTableTest(unittest.TestCase):
    """B4 일부: supplement.json 순서에서 쓸 수 있는 첫 후보 1개를 사유마다 고른다."""

    def setUp(self):
        self.cfg = config()
        self.table = slots.load("fallback/supplement.json")

    def _area_hold(self, pending=None, area_source=None):
        s, _ = answer_all(self.cfg, {"q_area": "not_listed"})  # → AREA_BOUNDARY_MISMATCH(agent 보류)
        if pending is not None:
            s.pending["switch_sources"] = pending
        s.area_source = area_source
        return s, S.run(s, OWNER_NORMAL, AREA, True, self.cfg)

    def test_switch_source_skipped_without_offer(self):
        _, r = self._area_hold()
        self.assertEqual([(g["action"], g["question_id"]) for g in r.hold_guide], [("reask", "q_area")])

    def test_switch_source_first_when_offered(self):
        _, r = self._area_hold(["sample"])
        want = self.table["rules"]["AREA_BOUNDARY_MISMATCH"]["any"][0]
        self.assertEqual(r.hold_guide, [{"code": "AREA_BOUNDARY_MISMATCH", "action": "switch_source",
                                         "text": want["text"], "question_id": None}])

    def test_current_source_not_offered_again(self):
        _, r = self._area_hold(["sample"], area_source="sample")
        self.assertEqual(r.hold_guide[0]["action"], "reask")

    def test_one_guide_per_reason(self):
        held = ComparisonResult(status="hold", hold_reasons=[
            HoldReason(code="INSUFFICIENT_COMMON_MONTHS", fix="엔진 문장"),
            HoldReason(code="TOTAL_UNCERTAIN", fix=""),
        ])
        guide = run.explain_hold(held, offered=["sample"])
        self.assertEqual([(g["code"], g["action"]) for g in guide],
                         [("INSUFFICIENT_COMMON_MONTHS", "reupload"), ("TOTAL_UNCERTAIN", "reupload")])
        self.assertEqual(guide[0]["text"], "엔진 문장")  # 기본 동작과 같으면 engine fix를 쓴다
        self.assertEqual(guide[1]["text"], self.table["rules"]["TOTAL_UNCERTAIN"]["unknown"][0]["text"])

    def test_no_candidate_is_final_hold(self):
        s, _ = answer_all(self.cfg, {"q_changes": "opened"})  # → STATUS_OR_CHANNEL_CHANGE, 후보는 흐름 보기뿐
        with mock.patch("backend.agent.slots.tool_available", lambda name: name != "area_trend"):
            r = S.run(s, OWNER_NORMAL, AREA, True, self.cfg)
        self.assertEqual((r.kind, r.hold_guide, r.reruns_left), ("hold", [], 0))
        self.assertEqual(r.sentences, report_text.final_hold(["STATUS_OR_CHANNEL_CHANGE"]))
        self.assertIsNone(r.comparison["my_change_pct"])
        with self.assertRaises(ValueError):
            S.rerun(s, {"kind": "reask", "question_id": "q_changes"}, self.cfg)


class FinalHoldTextTest(unittest.TestCase):
    """B6: 최종 보류 문장과 자료를 바꿨을 때의 한계 문장."""

    def setUp(self):
        self.table = slots.load("fallback/supplement.json")

    def test_uses_table_text_only(self):
        rule = self.table["rules"]["INSUFFICIENT_COMMON_MONTHS"]
        self.assertEqual(report_text.final_hold(["INSUFFICIENT_COMMON_MONTHS"]), [
            f"이번에는 비교하지 않았어요. 이유: {rule['headline']}",
            f"비교하려면 다음이 필요해요: {rule['need']}",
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


class TrendOnlyRerunTest(unittest.TestCase):
    """B3: 보류 안내의 suggest_trend_only를 그대로 따라가면 동네 흐름 결과(reference_only)까지 간다."""

    def test_follow_guide_to_trend_result(self):
        cfg = config()
        s, _ = answer_all(cfg, {"q_changes": "opened"})
        held = S.run(s, OWNER_NORMAL, AREA, True, cfg)
        guide = held.hold_guide[0]
        self.assertEqual((guide["action"], guide["question_id"]), ("suggest_trend_only", "q_purpose"))
        s, step = S.rerun(s, {"kind": "reask", "question_id": guide["question_id"]}, cfg)
        self.assertEqual(step.question_id, "q_purpose")
        self.assertNotIn("changes", s.slots)  # 목적에 딸린 답(매출 종류·가게 변화)은 비워져 보류가 다시 나지 않는다
        self.assertEqual((s.slots["area"], s.slots["biz_cd"]), ("샘플동", "S00000"))  # 동네·업종은 그대로
        s, step = S.answer(s, "q_purpose", cfg, value="trend_only")
        self.assertEqual(step.kind, "ready")
        r = S.run(s, None, AREA, True, cfg)
        self.assertEqual((r.kind, r.plan_id, r.comparison["status"]), ("result", "trend_only", "reference_only"))
        self.assertEqual(s.holds, 1)  # 흐름 결과는 보류가 아니라 재판정 횟수를 쓰지 않는다


class SupplementPlanCheckTest(unittest.TestCase):
    """B7: 보강 재실행은 계획을 새로 만들지 않는다. candidates는 계획 도구가 아니다."""

    def test_rerun_keeps_validated_plan(self):
        cfg = config()
        s, _ = answer_all(cfg)
        S.run(s, OWNER_MISSING_APR, AREA, True, cfg)
        before = s.plan
        s.pending["switch_sources"] = ["sample"]
        S.rerun(s, {"kind": "switch_source", "source": "sample"}, cfg, OWNER_MISSING_APR, AREA, True)
        S.rerun(s, {"kind": "reupload"}, cfg, OWNER_NORMAL, AREA, True)
        self.assertIs(s.plan, before)
        self.assertEqual(plan_mod.validate(s.plan, s), (True, []))

    def test_candidates_is_not_a_plan_tool(self):
        cfg = config()
        s, _ = answer_all(cfg)
        bad = dict(s.plan, steps=[{"tool": "candidates"}, *s.plan["steps"]])
        ok, violations = plan_mod.validate(bad, s)
        self.assertFalse(ok)
        self.assertTrue(violations)


class SupplementSendBoundaryTest(unittest.TestCase):
    """B8: 비교 자료 코드·사장님 파일명이 보강 재실행 뒤 외부 AI 요청에 들어가지 않는다."""

    def test_source_and_filename_never_sent(self):
        adapter = FakeAdapter()
        cfg = config(adapter)
        s, _ = answer_all(cfg)
        with tempfile.TemporaryDirectory() as tmp:
            owner = Path(tmp) / f"{SECRET}_매출.csv"
            shutil.copy(OWNER_MISSING_APR, owner)
            S.run(s, str(owner), AREA, True, cfg)
            s.pending["switch_sources"] = [SECRET]
            S.rerun(s, {"kind": "switch_source", "source": SECRET}, cfg, str(owner), AREA, True)
        sent = len(adapter.requests)
        s, step = S.rerun(s, {"kind": "reask", "question_id": "q_area"}, cfg)  # 이 뒤로 외부 AI가 다시 불린다
        s, step = S.answer(s, step.question_id, cfg, value="샘플동")
        self.assertGreater(len(adapter.requests), sent)
        self.assertFalse(any(SECRET in body for body in adapter.bodies))


class SupplementAiIndependentTest(unittest.TestCase):
    """B11: 외부 AI를 끄거나 막혀도 보류 안내·재판정·최종 보류 결과가 같다."""

    @staticmethod
    def _flow(cfg):
        s, _ = answer_all(cfg)
        out = [S.run(s, OWNER_MISSING_APR, AREA, True, cfg)]
        out += [S.rerun(s, {"kind": "reupload"}, cfg, OWNER_MISSING_APR, AREA, True) for _ in range(2)]
        return [(r.kind, r.hold_guide, r.sentences, r.reruns_left, r.comparison) for r in out]

    def test_same_result_off_and_blocked(self):
        off = self._flow(config())
        blocked = self._flow(config(FakeAdapter(http_500())))
        self.assertEqual(off, blocked)
        self.assertEqual([x[3] for x in off], [2, 1, 0])


if __name__ == "__main__":
    unittest.main()


class NoAreaDataTest(unittest.TestCase):
    """SH-033: 고른 동네·업종의 비교 자료가 아예 없으면 '빠진 달 채우기'가 아니라 동네 다시 고르기로 안내한다."""

    def test_engine_code_guide_and_final_text(self):
        from decimal import Decimal
        from backend.engine.compare import compare
        my = {f"2021{m:02d}": Decimal(1000) for m in range(1, 7)}
        held = compare(my, {}, "card")
        self.assertEqual([r.code for r in held.hold_reasons], ["NO_AREA_DATA"])
        guide = run.explain_hold(held)
        self.assertEqual([(g["action"], g["question_id"]) for g in guide], [("reask", "q_area")])
        for text in [held.hold_reasons[0].fix, guide[0]["text"], *report_text.final_hold(["NO_AREA_DATA"])]:
            self.assertNotIn("빠진 달", text)


class HoldCauseTest(unittest.TestCase):
    """SH-033: 공통 월 부족도 원인(내 파일 빠진 달·기간 안 겹침·비교 자료 빠진 달)마다 다른 안내와 최종 문장."""

    def _case(self, my_months, area_months):
        from decimal import Decimal
        from backend.engine.compare import compare
        held = compare({m: Decimal(1000) for m in my_months}, {m: Decimal(1000) for m in area_months}, "card")
        reason = held.to_dict()["hold_reasons"][0]
        guide = run.explain_hold(held)[0]
        return reason, guide, report_text.final_hold([reason])

    def test_each_cause(self):
        full = [f"2021{m:02d}" for m in range(1, 7)]
        no_apr = [m for m in full if m != "202104"]
        cases = {  # 원인: (내 달, 비교 자료 달, side, 안내 동작, 최종 문장에 들어갈 말)
            "owner": (no_apr, full, "owner", "reupload", "내 매출 파일에 빠진 달"),
            "period": ([f"2019{m:02d}" for m in range(1, 7)], full, "period", "reupload", "기간이 겹치지 않아요"),
            "area": (full, no_apr, "area", "reask", "비교 자료에 빠진 달"),
        }
        for name, (my, area, side, action, final_word) in cases.items():
            with self.subTest(name):
                reason, guide, final = self._case(my, area)
                self.assertEqual((reason["code"], reason["side"]), ("INSUFFICIENT_COMMON_MONTHS", side))
                self.assertEqual(guide["action"], action)
                self.assertIn(final_word, final[0])
                if side != "owner":  # 사장님 파일 탓이 아니면 '빠진 달의 매출을 채우라'고 하지 않는다
                    for text in [reason["fix"], guide["text"], *final]:
                        self.assertNotIn("매출을 채워", text)
