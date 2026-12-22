"""test_api.py — Flask endpoints: validation, access rules, limits and streaming."""
import json
import os
import unittest
from unittest.mock import patch

import app as app_module
from security import RateLimiter

RESULT = {"session_id": "SIQ-1", "response": "hi"}


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        for limiter in (app_module.per_client, app_module.per_day):
            limiter.reset()
        p = patch.object(app_module, "run_investigation", return_value=RESULT)
        self.run_mock = p.start()
        self.addCleanup(p.stop)

    def ask(self, path="/api/query", **body):
        return self.client.post(path, json=body)


class TestQuery(ApiTestCase):
    def test_success(self):
        self.assertEqual(self.ask(query="hello").json, {"success": True, **RESULT})

    def test_bad_input_is_rejected(self):
        for body in ({}, {"query": " "}, {"query": 5}, {"query": "x" * 2001},
                     {"query": "x", "customer_id": 7}, {"query": "x", "conversation_id": "y" * 65}):
            with self.subTest(body=str(body)[:40]):
                self.assertEqual(self.ask(**body).status_code, 400)
        self.assertEqual(self.client.post("/api/query", json=["x"]).status_code, 400)
        self.assertEqual(self.client.post("/api/query", data="nope").status_code, 400)

    def test_internal_errors_are_not_shown(self):
        self.run_mock.side_effect = RuntimeError("password=hunter2")
        response = self.ask(query="hello")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("hunter2", response.text)

    def test_too_many_requests(self):
        codes = [self.ask(query="x").status_code for _ in range(app_module.per_client.limit + 1)]
        self.assertEqual(codes[-2:], [200, 429])


class TestStream(ApiTestCase):
    def lines(self):
        return [json.loads(l) for l in self.ask("/api/query/stream", query="x").text.splitlines()]

    def test_steps_then_result(self):
        def run(query, customer_id, conversation_id=None, on_step=None):
            on_step("GuardrailsAgent")
            return RESULT
        self.run_mock.side_effect = run
        self.assertEqual(self.lines(), [{"type": "step", "agent": "GuardrailsAgent"},
                                        {"type": "result", "data": {"success": True, **RESULT}}])

    def test_error_ends_the_stream_safely(self):
        self.run_mock.side_effect = RuntimeError("password=hunter2")
        last = self.lines()[-1]
        self.assertEqual(last["type"], "error")
        self.assertNotIn("hunter2", last["error"])


class TestAdmin(ApiTestCase):
    PATHS = ("/api/traces", "/api/tickets", "/api/session/SIQ-1")

    def test_closed_when_no_token_is_configured(self):
        with patch.dict(os.environ, {"ADMIN_TOKEN": ""}):
            for path in self.PATHS:
                self.assertEqual(self.client.get(path).status_code, 403, path)
            self.assertEqual(self.client.post("/api/traces/clear").status_code, 403)

    def test_token_is_checked(self):
        with patch.dict(os.environ, {"ADMIN_TOKEN": "right"}):
            for path in self.PATHS:
                self.assertEqual(self.client.get(path).status_code, 401, path)
                bad = self.client.get(path, headers={"Authorization": "Bearer wrong"})
                good = self.client.get(path, headers={"Authorization": "Bearer right"})
                self.assertEqual((bad.status_code, good.status_code), (401, 200), path)


class TestPublicData(ApiTestCase):
    def test_all_customers_are_listed_without_private_fields(self):
        rows = self.client.get("/api/customers").json
        self.assertEqual(len(rows), 25)
        self.assertEqual(set(rows[0]), {"id", "name", "company", "plan", "status"})

    def test_only_known_sites_may_call_the_api(self):
        for origin, allowed in (("http://localhost:5173", True), ("https://evil.example", False)):
            headers = self.client.get("/api/health", headers={"Origin": origin}).headers
            self.assertEqual("Access-Control-Allow-Origin" in headers, allowed, origin)


class TestRateLimiter(unittest.TestCase):
    def test_window_slides(self):
        now = [0.0]
        limiter = RateLimiter(2, 60, clock=lambda: now[0])
        self.assertEqual([limiter.allow("a") for _ in range(3)], [True, True, False])
        self.assertTrue(limiter.allow("b"))
        now[0] = 61
        self.assertTrue(limiter.allow("a"))


if __name__ == "__main__":
    unittest.main()
