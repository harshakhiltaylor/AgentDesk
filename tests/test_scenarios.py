"""
test_scenarios.py — The live evaluation as unit tests, one per scenario.

These call the real LLM, so they only run when asked:
  RUN_LIVE_EVALS=1 python -m unittest tests.test_scenarios
For a report with scores, use:  python -m evals.runner
"""
import os
import unittest

from evals.runner import load_scenarios, run_scenario


@unittest.skipUnless(os.getenv("RUN_LIVE_EVALS") == "1", "set RUN_LIVE_EVALS=1 to call the real LLM")
class TestAgentScenarios(unittest.TestCase):
    pass


def _make_test(scenario):
    def test(self):
        row = run_scenario(scenario)
        self.assertEqual(row["failed_checks"], [], row.get("error") or row.get("judge_reason"))
    test.__doc__ = scenario["query"][:60]
    return test


for _scenario in load_scenarios():
    setattr(TestAgentScenarios, f"test_scenario_{_scenario['id']:02}", _make_test(_scenario))

if __name__ == "__main__":
    unittest.main()
