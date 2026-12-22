"""The result says why agents failed, in codes that are safe to show."""
import json
import unittest

import httpx
import openai

from tests.test_graph_behaviour import FakeLLM, GraphTestCase
from agents.llm_client import failure_cause

REQUEST = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


def api_error(kind, status, message):
    return kind(message, response=httpx.Response(status, request=REQUEST), body=None)


DAILY = api_error(openai.RateLimitError, 429,
                  "Rate limit reached in organization `org_secret` on requests per day (RPD): Limit 100, Used 100")
PER_MINUTE = api_error(openai.RateLimitError, 429, "Rate limit reached on tokens per minute (TPM): Limit 8000")


class TestFailureCause(unittest.TestCase):
    def test_each_error_has_its_own_cause(self):
        for error, cause in (
            (DAILY, "daily_limit"),
            (PER_MINUTE, "rate_limit"),
            (api_error(openai.AuthenticationError, 401, "Invalid API Key"), "bad_key"),
            (api_error(openai.InternalServerError, 503, "Service unavailable"), "provider_down"),
            (openai.APITimeoutError(request=REQUEST), "unreachable"),
            (openai.APIConnectionError(request=REQUEST), "unreachable"),
            (api_error(openai.BadRequestError, 400, "json_validate_failed"), "bad_reply"),
            (ValueError("not JSON"), "bad_reply"),
            (api_error(openai.NotFoundError, 404, "model not found"), "other"),
            (RuntimeError("surprise"), "other"),
        ):
            with self.subTest(error=error):
                self.assertEqual(failure_cause(error), cause)


class TestCausesInResult(GraphTestCase):
    def test_every_agent_failing_on_the_daily_limit_gives_one_cause(self):
        llm = FakeLLM(router=DAILY, account=DAILY, feature=DAILY, escalation=DAILY, synthesis=DAILY)
        result = self.investigate(llm, "We have 15 users on 10 seats", "CUST-004")
        self.assertIn("SynthesisAgent", result["failed_agents"])
        self.assertEqual(result["failure_causes"], ["daily_limit"])
        self.assertNotIn("org_secret", json.dumps(result, default=str))

    def test_guardrail_failure_has_a_cause(self):
        self.assertEqual(self.investigate(FakeLLM(guardrail=PER_MINUTE))["failure_causes"], ["rate_limit"])

    def test_empty_reply_is_a_bad_reply(self):
        self.assertEqual(self.investigate(FakeLLM(synthesis=""))["failure_causes"], ["bad_reply"])

    def test_causes_do_not_leak_into_the_next_run(self):
        self.investigate(FakeLLM(synthesis=DAILY))
        self.assertEqual(self.investigate(FakeLLM())["failure_causes"], [])


if __name__ == "__main__":
    unittest.main()
