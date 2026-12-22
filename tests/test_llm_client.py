"""test_llm_client.py — Model fallback and waiting. The Groq client is replaced."""
import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agents import llm_client


class Limited(Exception):
    def __init__(self, retry_after):
        super().__init__("429 rate_limit")
        self.response = SimpleNamespace(headers={"retry-after": str(retry_after)})


class TestRateLimits(unittest.TestCase):
    def call(self, outcomes):
        """Run chat() with one outcome per API call. Returns (reply or error, models, waits)."""
        outcomes, models, waits = iter(outcomes), [], []

        def create(model, **_):
            models.append(model)
            outcome = next(outcomes)
            if isinstance(outcome, Exception):
                raise outcome
            return SimpleNamespace(usage=None, choices=[
                SimpleNamespace(message=SimpleNamespace(content=outcome))])

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with patch.object(llm_client, "groq", client), contextlib.redirect_stdout(io.StringIO()), \
                patch.object(llm_client.time, "sleep", waits.append):
            try:
                reply = llm_client.chat("s", "u")[0]
            except Exception as e:
                reply = e
        return reply, models, waits

    def test_limited_model_is_skipped_without_waiting(self):
        reply, models, waits = self.call([Limited(30), "ok"])
        self.assertEqual((reply, models, waits), ("ok", llm_client.MODELS, []))

    def test_when_all_are_limited_it_waits_once_then_retries(self):
        reply, models, waits = self.call([Limited(9), Limited(4), "ok"])
        self.assertEqual((reply, waits), ("ok", [4]))
        self.assertEqual(models, llm_client.MODELS + llm_client.MODELS[:1])

    def test_long_waits_are_refused(self):
        reply, _, waits = self.call([Limited(600), Limited(900)])
        self.assertIsInstance(reply, Limited)
        self.assertEqual(waits, [])

    def test_client_does_not_retry_in_secret(self):
        self.assertEqual(llm_client.groq.max_retries, 0)


if __name__ == "__main__":
    unittest.main()
