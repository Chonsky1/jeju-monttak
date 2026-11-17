"""agent 계획 고르기·검증 테스트 (G5, R1~R11)."""

import copy
import unittest
from unittest import mock

from backend.agent import plan, slots
from backend.tests.agent_helpers import answer_all, config


def rule_plan(plan_id):
    return copy.deepcopy(slots.load("fallback/plans.json")["plans"][plan_id])


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.session, _ = answer_all(config())

    def test_rule_plan_passes(self):
        ok, v = plan.validate(rule_plan("area_vs_me.card"), self.session)
        self.assertTrue(ok, v)

    def test_trend_plans_follow_availability(self):
        self.assertTrue(plan.usable("trend_only"))  # A의 area_trend 연결 후
        with mock.patch("backend.agent.slots.tool_available", lambda name: name != "area_trend"):
            self.assertFalse(plan.usable("trend_only"))
            self.assertFalse(plan.usable("area_vs_me.none"))
            self.assertTrue(plan.usable("area_vs_me.card"))

    def assertRejected(self, p, rule):
        ok, v = plan.validate(p, self.session)
        self.assertFalse(ok)
        self.assertIn(rule, v)

    def test_unregistered_tool(self):
        p = rule_plan("area_vs_me.card")
        p["steps"].append({"tool": "send_email"})
        self.assertRejected(p, "R1")

    def test_plan_must_match_answers(self):
        p = rule_plan("area_vs_me.total")
        self.assertRejected(p, "R2")

    def test_diagnose_without_check(self):
        p = rule_plan("area_vs_me.card")
        p["steps"] = p["steps"][1:]
        self.assertRejected(p, "R3")

    def test_offer_card_on_hold(self):
        p = rule_plan("area_vs_me.card")
        p["steps"][1]["on"]["hold"] = ["offer_card"]
        self.assertRejected(p, "R6")

    def test_why_digits_and_banned(self):
        for why in ("세 달 기준 3개월 비교", "３개월 비교", "매출 하락의 원인을 찾음"):
            p = rule_plan("area_vs_me.card")
            p["why"] = why
            self.assertRejected(p, "schema_why")

    def test_bad_args(self):
        p = rule_plan("area_vs_me.card")
        p["steps"][1]["args"]["owner_csv"] = "C:/secret.csv"
        self.assertRejected(p, "R9")

    def test_summary_is_list_of_str(self):
        lines = plan.summary(rule_plan("area_vs_me.card"))
        self.assertTrue(lines and all(isinstance(x, str) for x in lines))


if __name__ == "__main__":
    unittest.main()
