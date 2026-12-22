"""
graph.py
--------
Dynamic Routing Loop — Strategy .

The Orchestrator is the ONLY router. Every agent returns to it.
It re-evaluates after each agent using fresh findings.

Graph:
  START
    │
    ▼
  orchestrator ◄─────────────────────────────────┐
    │                                             │
    ├─ next_agent="account"  → account_node  ────┤
    ├─ next_agent="feature"  → feature_node  ────┤
    ├─ next_agent="contract" → contract_node ────┤
    └─ next_agent="escalation" → escalation_node
                                      │
                                 synthesis_node
                                      │
                                     END

Key design points:
  1. initial_state has next_agent="" — Orchestrator decides FIRST call too.
  2. Every specialist loops back to Orchestrator via route_after_agent.
  3. Only after EscalationAgent does the graph go to synthesis → END.
  4. MAX_ITERATIONS cap prevents infinite loops.
"""
import logging
import uuid
import time
from typing import Literal

from langgraph.graph import StateGraph, START, END

from database import repository as repo
from memory.graph_state import SupportState
from agents.llm_client import failure_causes
from agents.nodes import (
    orchestrator_node, account_node, feature_node,
    contract_node, escalation_node, synthesis_node,
    guardrails_node, load_customer_context, load_history,
)
import monitoring.tracer as T

logger = logging.getLogger("agentdesk.graph")

MAX_ITERATIONS = 8


# ─────────────────────────────────────────────────────────────
# ROUTING FUNCTIONS
# ─────────────────────────────────────────────────────────────

def route_from_guardrails(state: SupportState) -> Literal["orchestrator", "end"]:
    """
    Called after the pre-execution guardrail check.
    Ends the run if the query was stopped; otherwise starts orchestrator.
    Synthesis is skipped so the blocked query never reaches another LLM call.
    """
    if "GuardrailsAgent" in (state.get("completed_agents") or []):
        return "end"
    return "orchestrator"


def route_from_orchestrator(state: SupportState) -> Literal[
    "account", "feature", "contract", "escalation"
]:
    """
    Called after every Orchestrator run.
    Reads next_agent from state and routes there.
    Falls back to escalation if max iterations exceeded.
    """
    if state.get("iteration", 0) >= MAX_ITERATIONS:
        return "escalation"
    next_agent = state.get("next_agent", "escalation")
    # Ensure it's a valid target
    if next_agent not in {"account", "feature", "contract", "escalation"}:
        return "escalation"
    return next_agent


def route_after_agent(state: SupportState) -> Literal["orchestrator", "synthesis"]:
    """
    Called after every specialist agent.
    - After EscalationAgent → go to synthesis (investigation complete)
    - After any other agent → return to Orchestrator for re-evaluation
    """
    last_agent = (state.get("completed_agents") or [""])[-1]
    if "Escalation" in last_agent:
        return "synthesis"
    return "orchestrator"


# ─────────────────────────────────────────────────────────────
# BUILD GRAPH
# ─────────────────────────────────────────────────────────────

def build_graph():
    g = StateGraph(SupportState)

    # Register nodes
    g.add_node("guardrails", T.traced_node("GuardrailsAgent", guardrails_node))
    g.add_node("orchestrator", T.traced_node("OrchestratorAgent", orchestrator_node))
    g.add_node("account", T.traced_node("AccountAgent", account_node))
    g.add_node("feature", T.traced_node("FeatureAgent", feature_node))
    g.add_node("contract", T.traced_node("ContractAgent", contract_node))
    g.add_node("escalation", T.traced_node("EscalationAgent", escalation_node))
    g.add_node("synthesis", T.traced_node("SynthesisAgent", synthesis_node))

    # START goes to Guardrails — gateway safety check runs first
    g.add_edge(START, "guardrails")

    # Guardrails conditional routing: safe → orchestrator | stopped → END
    g.add_conditional_edges(
        "guardrails",
        route_from_guardrails,
        {
            "orchestrator": "orchestrator",
            "end":          END,
        }
    )

    # Orchestrator → one of the four specialists (dynamic, based on next_agent)
    g.add_conditional_edges(
        "orchestrator",
        route_from_orchestrator,
        {
            "account":    "account",
            "feature":    "feature",
            "contract":   "contract",
            "escalation": "escalation",
        },
    )

    # Every specialist → back to Orchestrator OR to synthesis
    for node in ["account", "feature", "contract", "escalation"]:
        g.add_conditional_edges(
            node,
            route_after_agent,
            {
                "orchestrator": "orchestrator",
                "synthesis":    "synthesis",
            },
        )

    # Synthesis → END
    g.add_edge("synthesis", END)

    return g.compile()


support_graph = build_graph()


# ─────────────────────────────────────────────────────────────
# PUBLIC RUN FUNCTION
# ─────────────────────────────────────────────────────────────

def run_investigation(query: str, customer_id: str = None, conversation_id: str = None,
                      on_step=None) -> dict:
    """
    Answer one query. Pass the returned conversation_id back in to ask a follow-up.
    on_step(agent_name) is called each time an agent starts.
    """
    conversation_id = conversation_id or uuid.uuid4().hex
    session_id = f"SIQ-{uuid.uuid4().hex[:8].upper()}"
    with T.investigation(session_id, query, customer_id, on_step):
        return _run(session_id, query, customer_id, conversation_id)


def _run(session_id: str, query: str, customer_id: str | None, conversation_id: str) -> dict:
    t0 = time.time()

    initial_state: SupportState = {
        "session_id":   session_id,
        "query":        query,
        "customer_id":  customer_id,
        "history":      load_history(conversation_id, customer_id),

        # ── Dynamic routing ───────────────────────────────
        # next_agent is EMPTY — Orchestrator decides on its very first call
        "next_agent":   "",
        "iteration":    0,

        # ── Display / plan info ───────────────────────────
        "investigation_plan": [],
        "plan_reasoning":     "",
        "complexity":         "medium",
        "feature_hint":       None,
        "issue_date":         None,

        # ── Account metadata (from the database, before any agent runs) ─
        **load_customer_context(session_id, customer_id),
        "sla_breach":     None,

        # ── Accumulating lists ────────────────────────────
        "findings":  [],
        "decisions": [],
        "conflicts": [],
        "messages":  [{"role": "user", "content": query}],

        # ── Escalation ────────────────────────────────────
        "should_escalate":   False,
        "escalation_reason": None,
        "escalation_ticket": None,

        # ── Output ────────────────────────────────────────
        "final_response": "",

        # ── Tracking ──────────────────────────────────────
        "completed_agents": [],
        "failed_agents":    [],
    }

    causes = []
    failure_causes.set(causes)
    final_state = support_graph.invoke(initial_state)

    # A stopped query is not remembered, so it cannot influence later answers
    if "GuardrailsAgent" not in final_state["completed_agents"]:
        try:
            repo.add_turn(conversation_id, customer_id, query, final_state["final_response"])
        except Exception as e:
            logger.error(f"Conversation turn not saved: {e}")

    elapsed = time.time() - t0
    T.session_end(
        session_id, elapsed,
        final_state.get("should_escalate", False),
        len(final_state.get("conflicts", [])),
        final_state.get("final_response", ""),
    )

    return {
        "session_id":        session_id,
        "conversation_id":   conversation_id,
        "response":          final_state.get("final_response", ""),
        "plan":              final_state.get("completed_agents", []),
        "plan_reasoning":    final_state.get("plan_reasoning", ""),
        "complexity":        final_state.get("complexity", "medium"),
        "escalated":         final_state.get("should_escalate", False),
        "escalation_ticket": final_state.get("escalation_ticket"),
        "conflicts":         final_state.get("conflicts", []),
        "findings":          final_state.get("findings", []),
        "decisions":         final_state.get("decisions", []),
        "failed_agents":     list(dict.fromkeys(final_state.get("failed_agents", []))),
        "failure_causes":    causes,
        "elapsed_s":         round(elapsed, 2),
    }
