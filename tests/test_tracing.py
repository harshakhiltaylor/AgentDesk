"""
test_tracing.py — Checks the OpenTelemetry spans produced by a real graph run.

Only the Groq HTTP client is replaced. Spans go to memory; nothing is exported.
"""
import contextlib
import io
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
os.environ.setdefault("GROQ_API_KEY", "offline-test-key")

from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

import agents.graph as graph
import agents.llm_client as llm_client
from database import repository as repo
from monitoring import telemetry, tracer

EXPORTER = InMemorySpanExporter()
telemetry.provider.add_span_processor(SimpleSpanProcessor(EXPORTER))

REPLIES = {
    "security guardrail": {"is_safe": True},
    "You are the Orchestrator": {"next_agent": "account", "reasoning": "r"},
    "You are the Account Agent": {"summary": "s"},
    "You are the Escalation Agent": {"should_escalate": False, "reason": "r"},
    "final reply to a customer": "final answer",
}


class FakeGroq:
    """Stands in for the OpenAI client. Models listed in `broken` raise."""

    def __init__(self, broken=()):
        self.broken = broken
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, model, messages, **_):
        if model in self.broken:
            raise RuntimeError("429 rate_limit")
        system, user = messages[0]["content"], messages[1]["content"]
        reply = next(r for marker, r in REPLIES.items() if marker in system)
        if "You are the Orchestrator" in system and "'AccountAgent'" in user:
            reply = {"next_agent": "escalation", "reasoning": "done"}
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return SimpleNamespace(
            model=model,
            usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7),
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class TracingTestCase(unittest.TestCase):
    def setUp(self):
        EXPORTER.clear()
        repo.clear_events()
        p = patch.object(llm_client.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def investigate(self, client=None, query="help", customer_id="CUST-001"):
        with patch.object(llm_client, "groq", client or FakeGroq()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.result = graph.run_investigation(query, customer_id)
        return EXPORTER.get_finished_spans()

    @staticmethod
    def named(spans, prefix):
        return [s for s in spans if s.name.startswith(prefix)]


class TestSpanTree(TracingTestCase):
    def test_spans_nest_as_investigation_agent_llm_or_tool(self):
        spans = self.investigate()
        root, = self.named(spans, "investigation")
        agents = self.named(spans, "invoke_agent")
        agent_ids = {a.context.span_id for a in agents}
        self.assertIsNone(root.parent)
        self.assertEqual({s.context.trace_id for s in spans}, {root.context.trace_id})
        self.assertTrue(all(a.parent.span_id == root.context.span_id for a in agents))
        self.assertTrue(all(c.parent.span_id in agent_ids for c in self.named(spans, "chat")))
        tools = [t for t in self.named(spans, "execute_tool")
                 if t.parent.span_id != root.context.span_id]
        self.assertTrue(tools)
        self.assertTrue(all(t.parent.span_id in agent_ids for t in tools))

    def test_every_agent_run_has_a_span(self):
        names = [s.attributes["gen_ai.agent.name"]
                 for s in self.named(self.investigate(), "invoke_agent")]
        self.assertEqual(names, ["GuardrailsAgent", "OrchestratorAgent", "AccountAgent",
                                 "OrchestratorAgent", "EscalationAgent", "SynthesisAgent"])

    def test_root_span_carries_session_and_outcome(self):
        root, = self.named(self.investigate(query="hello there"), "investigation")
        self.assertEqual(root.attributes["session.id"], self.result["session_id"])
        self.assertEqual(root.attributes["agentdesk.query"], "hello there")
        self.assertEqual(root.attributes["agentdesk.response"], "final answer")
        self.assertIs(root.attributes["agentdesk.escalated"], False)


class TestLLMSpans(TracingTestCase):
    def test_model_and_tokens_are_recorded(self):
        calls = self.named(self.investigate(), "chat")
        self.assertEqual(len(calls), 6)
        for call in calls:
            self.assertEqual(call.attributes["gen_ai.request.model"], llm_client.MODELS[0])
            self.assertEqual(call.attributes["gen_ai.usage.input_tokens"], 11)
            self.assertEqual(call.attributes["gen_ai.usage.output_tokens"], 7)

    def test_fallback_records_failed_and_real_model(self):
        main, backup = llm_client.MODELS[:2]
        calls = self.named(self.investigate(FakeGroq(broken=[main])), "chat")
        self.assertEqual([c.attributes["gen_ai.request.model"] for c in calls[:2]], [main, backup])
        self.assertEqual(calls[0].status.status_code, StatusCode.ERROR)
        self.assertNotEqual(calls[1].status.status_code, StatusCode.ERROR)

    def test_event_log_has_real_model_and_guardrail_call(self):
        self.investigate(FakeGroq(broken=[llm_client.MODELS[0]]))
        event = next(e for e in repo.list_events() if e["event"] == "llm.GuardrailsAgent")
        self.assertEqual(event["data"]["model"], llm_client.MODELS[1])
        self.assertEqual(event["session"], self.result["session_id"])

    def test_prompts_are_exported_only_when_enabled(self):
        key = "gen_ai.input.messages"
        self.assertNotIn(key, self.named(self.investigate(), "chat")[0].attributes)
        EXPORTER.clear()
        with patch.dict(os.environ, {telemetry.CAPTURE_CONTENT_ENV: "true"}):
            self.assertIn(key, self.named(self.investigate(), "chat")[0].attributes)


class TestFailures(TracingTestCase):
    def test_crash_closes_every_span_and_logs_the_error(self):
        with patch.object(tracer, "decision", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.investigate()
        spans = EXPORTER.get_finished_spans()
        root, = self.named(spans, "investigation")
        self.assertEqual(root.status.status_code, StatusCode.ERROR)
        self.assertEqual(repo.list_events()[-1]["event"], "session.error")

    def test_run_after_a_crash_gets_its_own_trace(self):
        self.test_crash_closes_every_span_and_logs_the_error()
        EXPORTER.clear()
        root, = self.named(self.investigate(), "investigation")
        self.assertIsNone(root.parent)

    def test_agent_with_failed_llm_is_marked_as_error(self):
        spans = self.investigate(FakeGroq(broken=llm_client.MODELS))
        guard, = self.named(spans, "invoke_agent")
        self.assertEqual(guard.status.status_code, StatusCode.ERROR)

    def test_failed_tool_is_marked_as_error(self):
        spans = self.investigate(customer_id="CUST-999")
        lookup = self.named(spans, "execute_tool lookup_customer")[0]
        self.assertEqual(lookup.status.status_code, StatusCode.ERROR)


class TestExportSetting(unittest.TestCase):
    def endpoint(self, **env):
        with patch.dict(os.environ, env, clear=True):
            return telemetry.export_endpoint()

    def test_no_endpoint_means_no_export(self):
        self.assertIsNone(self.endpoint())

    def test_standard_otlp_variables_enable_export(self):
        for name in ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
            with self.subTest(name=name):
                self.assertEqual(self.endpoint(**{name: "http://localhost:6006"}),
                                 "http://localhost:6006")

    def test_langfuse_keys_do_not_enable_export(self):
        self.assertIsNone(self.endpoint(LANGFUSE_PUBLIC_KEY="pk", LANGFUSE_SECRET_KEY="sk"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
