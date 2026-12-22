"""test_api.py — FastAPI endpoints: validation, access rules, limits and streaming."""
import json
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app as app_module
from security import RateLimiter
from tools.feature_tools import FeatureTools

RESULT = {"session_id": "SIQ-1", "response": "hi"}


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app_module.app, raise_server_exceptions=False)
        for limiter in (app_module.per_client, app_module.per_day):
            limiter.reset()
        p = patch.object(app_module, "run_investigation", return_value=RESULT)
        self.run_mock = p.start()
        self.addCleanup(p.stop)

    def ask(self, path="/api/query", **body):
        return self.client.post(path, json=body)


class TestQuery(ApiTestCase):
    def test_success(self):
        self.assertEqual(self.ask(query="hello").json(), {"success": True, **RESULT})

    def test_bad_input_is_rejected(self):
        for body in ({}, {"query": " "}, {"query": 5}, {"query": "x" * 2001},
                     {"query": "x", "customer_id": 7}, {"query": "x", "conversation_id": "y" * 65}):
            with self.subTest(body=str(body)[:40]):
                self.assertEqual(self.ask(**body).status_code, 400)
        self.assertEqual(self.client.post("/api/query", json=["x"]).status_code, 400)
        self.assertEqual(self.client.post("/api/query", content="nope").status_code, 400)

    def test_internal_errors_are_not_shown(self):
        self.run_mock.side_effect = RuntimeError("password=hunter2")
        response = self.ask(query="hello")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("hunter2", response.text)

    def test_errors_use_the_shape_the_frontend_reads(self):
        for response in (self.ask(query=""), self.client.get("/api/nothing-here")):
            self.assertIsInstance(response.json()["error"], str)

    def test_arguments_are_cleaned_and_passed_on(self):
        self.ask(query=" hi ", customer_id="", conversation_id="c1")
        self.assertEqual(self.run_mock.call_args.args, ("hi", None, "c1"))

    def test_large_bodies_are_refused(self):
        self.assertEqual(self.client.post("/api/query", content="x" * 70_000).status_code, 413)
        chunked = self.client.post("/api/query", content=iter([b"x"]))   # size not declared
        self.assertEqual(chunked.status_code, 411)
        self.run_mock.assert_not_called()

    def test_visitor_cannot_fake_their_address(self):
        """The proxy adds the real address last. Anything before it is written by the visitor."""
        with patch.dict(os.environ, {"BEHIND_PROXY": "true"}):
            def ask(forwarded):
                return self.client.post("/api/query", json={"query": "x"},
                                        headers={"X-Forwarded-For": forwarded}).status_code
            for i in range(app_module.per_client.limit):
                self.assertEqual(ask(f"9.9.9.{i}, 1.1.1.1"), 200)
            self.assertEqual(ask("8.8.8.8, 1.1.1.1"), 429)
            self.assertEqual(ask("2.2.2.2"), 200)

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


class TestStartup(unittest.TestCase):
    def test_startup_prepares_the_database(self):
        with patch.object(app_module.db, "setup") as setup:
            with TestClient(app_module.app) as client:
                self.assertEqual(client.get("/api/health").status_code, 200)
        setup.assert_called_once()

    def test_flask_is_gone(self):
        import sys
        self.assertNotIn("flask", sys.modules)


class TestPublicData(ApiTestCase):
    def test_all_customers_are_listed_without_private_fields(self):
        rows = self.client.get("/api/customers").json()
        self.assertEqual(len(rows), 25)
        self.assertEqual(set(rows[0]), {"id", "name", "company", "plan", "status"})

    def test_docs_are_the_ones_the_agents_read(self):
        docs = self.client.get("/api/knowledge").json()
        self.assertEqual(docs["plans"], FeatureTools().get_feature_matrix().data)
        by_id = {f["feature"]: f for f in docs["features"]}
        self.assertEqual(set(by_id), {"dark_mode", "api_access", "advanced_analytics", "sso", "webhooks"})
        for feature, doc in by_id.items():
            read_by_agent = FeatureTools().get_feature_documentation(feature).data
            self.assertEqual({k: v for k, v in doc.items() if k != "feature"}, read_by_agent)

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
