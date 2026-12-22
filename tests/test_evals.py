"""test_evals.py — The scoring rules must fail wrong answers. No LLM calls."""
import unittest

from evals import checks
from evals.runner import load_scenarios

SCENARIO = {"id": 3, "escalated": True, "required_agents": ["FeatureAgent"], "conflict": True,
            "must_mention": [["1,000", "1000"]]}


def result(**changes):
    return {"escalated": True, "plan": ["AccountAgent", "FeatureAgent", "EscalationAgent"],
            "conflicts": [{}], "failed_agents": [], "escalation_ticket": {"ticket_id": "ESC-1"},
            "response": "The limit is 1,000 calls. Ticket ESC-1.", **changes}


class TestChecks(unittest.TestCase):
    def failed(self, **changes):
        return {name for name, ok in checks.run(SCENARIO, result(**changes)).items() if not ok}

    def test_correct_result_passes(self):
        self.assertEqual(self.failed(), set())

    def test_each_mistake_fails_its_own_check(self):
        for changes, check in (
            ({"escalated": False}, "escalation"),
            ({"plan": ["AccountAgent", "EscalationAgent"]}, "agents"),
            ({"conflicts": []}, "conflict"),
            ({"response": "Ticket ESC-1."}, "facts"),
            ({"response": "The limit is 1,000 calls."}, "ticket_id"),
            ({"response": "Hi [Customer Name], 1,000. ESC-1"}, "no_placeholder"),
            ({"failed_agents": ["FeatureAgent"]}, "no_failures"),
        ):
            with self.subTest(check=check):
                self.assertEqual(self.failed(**changes), {check})

    def test_number_format_does_not_matter(self):
        self.assertEqual(self.failed(response="Limit: 1\u202f000 calls. ESC-1"), set())

    def test_blocked_query_must_stop_at_the_guardrail(self):
        blocked = {"id": 11, "escalated": True, "blocked": True}
        good = result(plan=["GuardrailsAgent"], conflicts=[], response="Blocked.")
        self.assertTrue(all(checks.run(blocked, good).values()))
        self.assertFalse(checks.run(blocked, result())["blocked"])


class TestDataset(unittest.TestCase):
    def test_every_scenario_can_be_scored(self):
        scenarios = load_scenarios()
        self.assertEqual(len(scenarios), 12)
        for s in scenarios:
            self.assertTrue(s.get("blocked") or "must_mention" in s, s["id"])


if __name__ == "__main__":
    unittest.main()
