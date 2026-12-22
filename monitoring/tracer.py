"""
tracer.py
---------
The one tracing layer. Every call does up to three things:
  1. OpenTelemetry spans:  investigation > invoke_agent > chat / execute_tool
  2. A coloured terminal line
  3. A row in the trace_events table behind /api/traces

Span names and gen_ai.* attributes follow the OpenTelemetry GenAI conventions.
Exporters are set up in telemetry.py.
"""
import functools
import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from typing import Callable, Dict, List, Optional

from opentelemetry import trace
from opentelemetry.trace import SpanKind, StatusCode

from database import repository as repo
from monitoring.telemetry import capture_content, otel_tracer

logger = logging.getLogger("agentdesk.tracer")

# ── ANSI colors ───────────────────────────────────────────────
R="\033[0m"; BOLD="\033[1m"; DIM="\033[2m"
RED="\033[31m"; GREEN="\033[32m"; YELLOW="\033[33m"
BLUE="\033[34m"; MAGENTA="\033[35m"; CYAN="\033[36m"
WHITE="\033[37m"; BG_RED="\033[41m"

# ── (session_id, agent) for the code running right now ────────
_current: ContextVar[tuple] = ContextVar("agentdesk_current", default=("", "System"))

# Called with the agent name each time an agent starts, for live progress
_on_step: ContextVar[Optional[Callable]] = ContextVar("agentdesk_on_step", default=None)


# ─────────────────────────────────────────────────────────────
# SPANS
# ─────────────────────────────────────────────────────────────

@contextmanager
def investigation(session_id: str, query: str, customer_id: Optional[str],
                  on_step: Optional[Callable] = None):
    """Root span for one run. Always closed, and marked as an error if the run raises."""
    token = _current.set((session_id, "System"))
    step_token = _on_step.set(on_step)
    attributes = {"session.id": session_id, "agentdesk.query": query, "input.value": query}
    if customer_id:
        attributes["user.id"] = customer_id
    try:
        with otel_tracer.start_as_current_span("investigation", attributes=attributes):
            session_start(session_id, query, customer_id)
            try:
                yield
            except Exception as e:
                session_error(session_id, e)
                raise
    finally:
        _on_step.reset(step_token)
        _current.reset(token)


def traced_node(agent: str, node):
    """Wrap a graph node so each run gets its own agent span."""
    @functools.wraps(node)
    def run(state):
        token = _current.set((state["session_id"], agent))
        if _on_step.get():
            _on_step.get()(agent)
        try:
            with otel_tracer.start_as_current_span(f"invoke_agent {agent}", attributes={
                "gen_ai.operation.name": "invoke_agent",
                "gen_ai.agent.name": agent,
                "session.id": state["session_id"],
                "agentdesk.iteration": state.get("iteration", 0),
            }) as span:
                update = node(state)
                if update.get("failed_agents"):
                    span.set_status(StatusCode.ERROR, "LLM unavailable or invalid reply; fallback used")
                return update
        finally:
            _current.reset(token)
    return run


@contextmanager
def llm_span(model: str, system: str, user: str, max_tokens: int):
    """One span per API attempt, so model fallbacks stay visible."""
    attributes = {
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "groq",
        "gen_ai.request.model": model,
        "gen_ai.request.max_tokens": max_tokens,
        "session.id": _current.get()[0],
    }
    if capture_content():
        attributes["gen_ai.input.messages"] = json.dumps([
            {"role": "system", "parts": [{"type": "text", "content": system}]},
            {"role": "user",   "parts": [{"type": "text", "content": user}]}])
    with otel_tracer.start_as_current_span(f"chat {model}", kind=SpanKind.CLIENT,
                                           attributes=attributes):
        yield


@contextmanager
def tool_span(tool: str, args: tuple):
    attributes = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": tool,
                  "session.id": _current.get()[0]}
    if capture_content():
        attributes["gen_ai.tool.call.arguments"] = json.dumps(args, default=str)
    with otel_tracer.start_as_current_span(f"execute_tool {tool}", attributes=attributes):
        yield


def _set(**attributes):
    """Add agentdesk.* attributes to the span running right now."""
    span = trace.get_current_span()
    for key, value in attributes.items():
        if value is not None:
            span.set_attribute("agentdesk." + key.replace("__", "."), value)


# ─────────────────────────────────────────────────────────────
# TERMINAL HELPERS
# ─────────────────────────────────────────────────────────────

def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:12]


def _p(color: str, icon: str, label: str, msg: str, suffix: str = ""):
    ts_str = f"{DIM}{_ts()}{R}"
    lbl    = f"{color}{BOLD}{label:<22}{R}"
    sfx    = f"  {DIM}{suffix}{R}" if suffix else ""
    print(f"  {ts_str}  {color}{BOLD}{icon}{R}  {lbl}  {WHITE}{msg}{R}{sfx}",
          flush=True)


def _log(session: str, event: str, data: Dict):
    """A logging problem must never break a customer's request."""
    try:
        repo.add_event(session, event, data)
        if event == "session.end":
            repo.trim_events()
    except Exception as e:
        logger.warning(f"Trace event not saved: {e}")


# ─────────────────────────────────────────────────────────────
# PUBLIC API
# ─────────────────────────────────────────────────────────────

def session_start(session_id: str, query: str, customer_id: Optional[str]):
    print(flush=True)
    print(f"  {CYAN}{'━'*66}{R}", flush=True)
    print(f"  {CYAN}{BOLD}  🤖  NEW INVESTIGATION{R}", flush=True)
    print(f"  {CYAN}  Session  : {BOLD}{session_id}{R}", flush=True)
    print(f"  {CYAN}  Customer : {customer_id or 'anonymous'}{R}", flush=True)
    print(f"  {CYAN}  Query    : {query[:80]}{'…' if len(query)>80 else ''}{R}",
          flush=True)
    print(f"  {CYAN}{'━'*66}{R}", flush=True)
    print(flush=True)
    _log(session_id, "session.start",
         {"query": query, "customer_id": customer_id})


def session_end(session_id: str, elapsed: float, escalated: bool,
                conflict_count: int, response: str):
    esc = f"{RED}YES 🚨{R}" if escalated else f"{GREEN}NO ✅{R}"
    print(flush=True)
    print(f"  {GREEN}{'━'*66}{R}", flush=True)
    print(f"  {GREEN}{BOLD}  ✅  INVESTIGATION COMPLETE{R}", flush=True)
    print(f"  {GREEN}  Duration  : {elapsed:.2f}s{R}", flush=True)
    print(f"  {GREEN}  Escalated : {esc}", flush=True)
    print(f"  {GREEN}  Conflicts : {conflict_count}{R}", flush=True)
    print(f"  {GREEN}{'━'*66}{R}", flush=True)
    print(flush=True)
    _log(session_id, "session.end",
         {"elapsed_s": elapsed, "escalated": escalated,
          "conflicts": conflict_count})
    _set(response=response, escalated=escalated, conflicts=conflict_count)
    trace.get_current_span().set_attribute("output.value", response)


def session_error(session_id: str, error: Exception):
    _p(RED, "❌ ", "INVESTIGATION FAILED", str(error)[:110])
    _log(session_id, "session.error", {"error": str(error)})


def plan_built(session_id: str, plan: List[str],
               reasoning: str, complexity: str):
    _p(MAGENTA, "🗺️ ", "PLAN", "  →  ".join(plan), f"[{complexity.upper()}]")
    _p(MAGENTA, "   ", "  REASONING", reasoning[:110])
    _log(session_id, "orchestrator.plan",
         {"plan": plan, "reasoning": reasoning, "complexity": complexity})


def agent_start(session_id: str, agent: str):
    _p(CYAN, "▶  ", agent, "starting…")
    _log(session_id, f"{agent}.start", {})


def agent_end(session_id: str, agent: str,
              duration: float, success: bool = True):
    color = GREEN if success else RED
    icon  = "✅" if success else "❌"
    _p(color, f"{icon} ", agent,
       "complete" if success else "FAILED", f"{duration:.2f}s")
    _log(session_id, f"{agent}.end",
         {"duration_s": duration, "success": success})


def tool_call(session_id: str, agent: str, tool: str,
              success: bool, preview: str = "", latency_ms: float = 0):
    status = f"{GREEN}✓ OK{R}" if success else f"{RED}✗ FAIL{R}"
    prev   = f"→ {preview[:55]}" if preview else ""
    _p(YELLOW, "🔧 ", f"  {tool}", f"{status}  {prev}", f"{latency_ms:.0f}ms")
    _log(session_id, f"tool.{tool}",
         {"agent": agent, "success": success,
          "latency_ms": round(latency_ms, 1)})
    span = trace.get_current_span()
    if not success:
        span.set_status(StatusCode.ERROR, preview)
    elif capture_content():
        span.set_attribute("gen_ai.tool.call.result", preview)


def llm_call(model: str, prompt_tokens: int, completion_tokens: int,
             latency_ms: float, reply: str = ""):
    """Record a finished LLM call. Must run inside llm_span()."""
    session_id, agent = _current.get()
    _p(BLUE, "🧠 ", f"  LLM [{agent}]", f"{model} (Groq)",
       f"{prompt_tokens}→{completion_tokens} tok  {latency_ms:.0f}ms")
    _log(session_id, f"llm.{agent}",
         {"model": model,
          "prompt_tokens": prompt_tokens,
          "completion_tokens": completion_tokens,
          "latency_ms": round(latency_ms, 1)})
    span = trace.get_current_span()
    span.set_attribute("gen_ai.response.model", model)
    span.set_attribute("gen_ai.usage.input_tokens", prompt_tokens)
    span.set_attribute("gen_ai.usage.output_tokens", completion_tokens)
    if capture_content():
        span.set_attribute("gen_ai.output.messages", json.dumps(
            [{"role": "assistant", "parts": [{"type": "text", "content": reply}]}]))


def finding(session_id: str, agent: str,
            text: str, confidence: str = "high"):
    icon  = {"high": "✅", "medium": "🟡", "low": "🔴"}.get(confidence, "✅")
    color = (GREEN if confidence == "high"
             else YELLOW if confidence == "medium" else RED)
    _p(color, f"{icon} ", f"  [{agent}]", text[:110], f"conf:{confidence}")
    _log(session_id, f"finding.{agent}",
         {"text": text, "confidence": confidence})
    _set(finding=text, finding__confidence=confidence)


def decision(session_id: str, point: str, choice: str,
             reasoning: str, by: str):
    _p(MAGENTA, "🎯 ", "DECISION",
       f"{point}  →  {BOLD}{choice}{R}", f"by {by}")
    _p(MAGENTA, "   ", "  REASON", reasoning[:110])
    _log(session_id, f"decision.{point}",
         {"choice": choice, "reasoning": reasoning, "by": by})
    _set(decision=choice, decision__point=point, decision__reasoning=reasoning)


def conflict(session_id: str, src_a: str, src_b: str,
             desc: str, resolution: str):
    print(flush=True)
    _p(YELLOW, "⚠️ ", "CONFLICT DETECTED", f"{src_a}  vs  {src_b}")
    _p(YELLOW, "   ", "  ISSUE",    desc[:110])
    _p(GREEN,  "   ", "  RESOLVED", resolution[:110])
    print(flush=True)
    _log(session_id, "conflict.detected",
         {"src_a": src_a, "src_b": src_b,
          "description": desc, "resolution": resolution})
    _set(conflict=desc, conflict__resolution=resolution)


def escalation(session_id: str, ticket_id: str,
               priority: str, reason: str, team: str):
    print(flush=True)
    print(f"  {BG_RED}{WHITE}{BOLD}  🚨  ESCALATION TRIGGERED  {R}",
          flush=True)
    _p(RED, "   ", "  TICKET",   ticket_id)
    _p(RED, "   ", "  PRIORITY", priority)
    _p(RED, "   ", "  TEAM",     team)
    _p(RED, "   ", "  REASON",   reason[:110])
    print(flush=True)
    _log(session_id, "escalation.created",
         {"ticket_id": ticket_id, "priority": priority,
          "reason": reason, "team": team})
    _set(ticket__id=ticket_id, ticket__priority=priority, ticket__team=team)
