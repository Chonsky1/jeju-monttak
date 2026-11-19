"""보강 후보 표(fallback/supplement.json) 형식 검사 (데이터 보강 1단계 B1).

실행 (레포 루트에서): python -m unittest discover -s backend/tests -t .
"""

import unittest

from backend.agent import report_text, slots
from backend.engine import contracts

ACTIONS = {"switch_source", "reupload", "reask", "suggest_trend_only"}
SIDES = ("owner", "area", "unknown")


def _hold_codes():
    return {v for k, v in vars(contracts).items() if k.startswith("HOLD_") and isinstance(v, str)}


class SupplementTableTest(unittest.TestCase):
    def setUp(self):
        self.table = slots.load("fallback/supplement.json")
        self.rules = self.table["rules"]

    def _candidates(self, rule):
        keys = ("any",) if "any" in rule else SIDES
        return [c for k in keys for c in rule[k]]

    def test_every_hold_code_has_rule(self):
        self.assertEqual(set(self.rules), _hold_codes())

    def test_rule_shape(self):
        for code, rule in self.rules.items():
            with self.subTest(code=code):
                self.assertTrue(rule["headline"] and rule["need"])
                if "any" not in rule:
                    self.assertEqual(set(SIDES) & set(rule), set(SIDES))
                for c in self._candidates(rule):
                    self.assertIn(c["action"], ACTIONS)
                    self.assertTrue(c["text"])

    def test_reask_points_to_real_question(self):
        qs = slots.questions()
        for rule in self.rules.values():
            for c in self._candidates(rule):
                if c["action"] == "reask":
                    self.assertIn(c["question_id"], qs)

    def test_unknown_side_keeps_current_rerun_first(self):
        # 엔진이 빠진 쪽을 알려 주기 전에는 지금 동작(questions.json rerun)이 맨 앞이어야 한다
        rerun = slots.load("fallback/questions.json")["rerun"]
        for code, rule in self.rules.items():
            with self.subTest(code=code):
                first = (rule["any"] if "any" in rule else rule["unknown"])[0]
                if code == "AREA_BOUNDARY_MISMATCH":
                    continue  # switch_source를 앞에 둠(계획 1-4절), reask는 두 번째
                self.assertEqual(first["action"], rerun[code]["action"])

    def test_no_banned_phrases(self):
        for rule in self.rules.values():
            texts = [rule["headline"], rule["need"]] + [c["text"] for c in self._candidates(rule)]
            for t in texts:
                self.assertFalse(report_text.has_banned(t), t)


if __name__ == "__main__":
    unittest.main()
