"""
nodes.py
--------
All LangGraph nodes for AgentDesk — Dynamic Routing Loop architecture.

Flow per investigation:
  Orchestrator → [any agent] → Orchestrator → [any agent] → ... → Escalation → Synthesis

The Orchestrator is the ONLY decision-maker. It is called:
  - At the very start (no findings yet) → picks first agent based on query
  - After every specialist agent → re-evaluates, picks next agent
  - Until it decides "escalation" → investigation ends

No agent order is hardcoded. The Orchestrator reasons dynamically.
"""
import json
import logging
import re
import time
from datetime import datetime, timedelta

from pydantic import BaseModel

from memory.graph_state import SupportState
from agents.app_pages import invented_pages, without_invented_pages
from agents.llm_client import chat, note_failure
from agents.schemas import ContractReply, EscalationReply, RouterReply, SpecialistReply
from database import repository as repo
from tools.account_tools    import AccountTools
from tools.feature_tools    import FeatureTools
from tools.contract_tools   import ContractTools
from tools.escalation_tools import EscalationTools
import monitoring.tracer as T

logger = logging.getLogger("agentdesk.nodes")

_account_tools    = AccountTools()
_feature_tools    = FeatureTools()
_contract_tools   = ContractTools()
_escalation_tools = EscalationTools()

GUARDRAIL_BLOCKED_MESSAGE = (
    "We can't process this request because it was flagged by our security checks. "
    "If you think this is a mistake, please rephrase your question or contact support."
)
GUARDRAIL_UNAVAILABLE_MESSAGE = (
    "We're unable to process your request right now. Please try again in a few minutes."
)
VALID_PRIORITIES = {"P1", "P2", "P3"}


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def _safe(session_id: str, agent: str, tool_fn, *args, fallback=None):
    t0 = time.time()
    with T.tool_span(tool_fn.__name__, args):
        r  = tool_fn(*args)
        ms = (time.time() - t0) * 1000
        T.tool_call(session_id, agent, r.tool_name, r.success,
                    str(r.data) if r.success else (r.error or ""), ms)
    return r.data if r.success else fallback


def _ask(agent: str, schema: type[BaseModel], system: str, user: str, **kwargs) -> tuple[dict, bool]:
    """Call the LLM for a JSON reply that fits `schema`. Returns (reply, ok); never raises."""
    try:
        raw, *_ = chat(system, user, json_mode=True, **kwargs)
        return schema.model_validate(_parse_json(raw)).model_dump(), True
    except Exception as e:
        logger.error(f"[{agent}] LLM call failed or reply was invalid: {e}")
        note_failure(e)
        return {}, False


def load_customer_context(sid: str, customer_id: str = None) -> dict:
    """Name, plan, status and contract from the database, so no agent depends on call order."""
    customer, found = {}, True
    if customer_id:
        with T.tool_span("lookup_customer", (customer_id,)):
            result = _account_tools.lookup_customer(customer_id)
            T.tool_call(sid, "System", result.tool_name, result.success, result.error or "")
        if not result.success and not result.not_found:
            raise RuntimeError("Customer database is unavailable")
        customer, found = result.data or {}, result.success
    return {
        "customer_name":  customer.get("name"),
        "customer_found": found,
        "customer_plan":  customer.get("plan", "unknown"),
        "account_status": customer.get("account_status", "unknown"),
        "contract_id":    customer.get("contract_id"),
    }


def load_history(conversation_id: str, customer_id: str = None) -> str:
    """The last turns of this conversation as text, shortened."""
    return "\n".join(f"Customer: {t['query'][:300]}\nSupport: {t['response'][:500]}"
                     for t in repo.recent_turns(conversation_id, customer_id))


def _history_block(state: SupportState) -> str:
    history = state.get("history")
    return f"=== EARLIER IN THIS CONVERSATION ===\n{history}\n\n" if history else ""


FEATURES = ("api_access", "webhooks", "sso", "advanced_analytics", "dark_mode", "custom_roles",
            "dedicated_support", "priority_support", "email_support", "basic_dashboard", "seats")
_FEATURE_WORDS = [(re.compile(pattern, re.I), feature) for pattern, feature in (
    (r"\bapi\b|rate limit", "api_access"),
    (r"webhook", "webhooks"),
    (r"\bsso\b|single sign|saml", "sso"),
    (r"analytic", "advanced_analytics"),
    (r"\bdark\b", "dark_mode"),
    (r"\broles?\b|permission", "custom_roles"),
    (r"dedicated support", "dedicated_support"),
    (r"priority support", "priority_support"),
    (r"\bseats?\b|licen[cs]|\busers?\b", "seats"),
)]


def _known_feature(hint: str | None, query: str) -> str | None:
    """Map the router's wording, or else the query, to a feature in the catalogue."""
    if hint in FEATURES:
        return hint
    for text in (hint, query):
        text = (text or "").replace("_", " ").replace("-", " ")
        for pattern, feature in _FEATURE_WORDS:
            if pattern.search(text):
                return feature
    return None


_PLACEHOLDER = re.compile(
    r"\[((?:customer|client|user|your|agent|representative|support)\b[^\]\n]{0,30})\](?!\()", re.I)


# The model likes look-alike characters, which break copying a ticket ID
_PLAIN_CHARACTERS = str.maketrans({"\u2011": "-", "\u202f": " ", "\u00a0": " "})


def _clean_reply(text: str, customer_name: str | None, ticket: dict | None) -> str:
    """Plain characters, no template leftovers like "[Customer Name]", ticket ID always present."""
    def value(match):
        about_customer = re.match(r"customer|client|user", match.group(1), re.I)
        return (customer_name or "there") if about_customer else "AgentDesk Support"
    text = _PLACEHOLDER.sub(value, text.translate(_PLAIN_CHARACTERS)).strip()
    if text and ticket and ticket["ticket_id"] not in text:
        text += f"\n\nYour ticket ID is {ticket['ticket_id']}."
    return text


# The duration must be tied to waiting, so "customer for 2 weeks" does not count.
_WAITING = re.compile(
    r"(?:wait(?:ing|ed)|no (?:response|reply|answer)|without (?:a )?(?:response|reply|answer))"
    r"\D{0,20}?(\d+)\s*(hour|day|week)s?\b", re.I)


def _issue_date_from_query(query: str) -> str | None:
    """Turn 'waiting 10 days' or 'no reply for 3 hours' into an ISO timestamp."""
    m = _WAITING.search(query)
    if not m:
        return None
    amount, unit = m.groups()
    try:
        started = datetime.now() - timedelta(**{unit.lower() + "s": int(amount)})
    except OverflowError:
        return None
    return started.isoformat(timespec="seconds")


def _resolve_issue_date(state: SupportState) -> tuple[str | None, str]:
    """Best issue date and its source: open ticket, then the query, then the router's guess."""
    if state.get("customer_id"):
        ticket = _safe(state["session_id"], "ContractAgent",
                       _contract_tools.get_unanswered_ticket, state["customer_id"])
        if ticket:
            return ticket["created_at"], "support_ticket"
    stated = _issue_date_from_query(state["query"])
    if stated:
        return stated, "customer_statement"
    guessed = state.get("issue_date")
    return (guessed, "model_extracted") if guessed else (None, "none")


def _mandatory_escalation(state: SupportState) -> tuple[str, str] | None:
    """Business rules the LLM cannot override. Returns (issue_type, reason)."""
    if not state.get("customer_found", True):
        return "unknown_customer", (
            f"Customer ID {state['customer_id']} does not exist — identity must be checked by a person.")
    if state.get("account_status") == "suspended":
        return "account_suspension", "Account is suspended — requires Account Management."
    breach = state.get("sla_breach")
    if breach:
        source = {"support_ticket": "open support ticket",
                  "customer_statement": "customer's stated waiting time"}[breach["source"]]
        return "sla_violation", (
            f"SLA of {breach['sla_hours']}h exceeded: {breach['hours_elapsed']}h elapsed "
            f"(based on {source}).")
    return None


def _parse_json(raw: str) -> dict:
    if not raw:
        return {}
    clean = re.sub(r"```(?:json|JSON)?", "", raw).strip().strip("`").strip()
    try:
        return json.loads(clean)
    except Exception:
        pass
    for start_match in re.finditer(r'\{', clean):
        start = start_match.start()
        depth = 0
        for i, ch in enumerate(clean[start:], start):
            if ch == '{':   depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    try:    return json.loads(clean[start:i+1])
                    except: break
    return {}


def _fmt(data) -> str:
    if data is None:                    return "Not available"
    if isinstance(data, (dict, list)):  return json.dumps(data, indent=2)
    return str(data)


def _finding(agent: str, summary: str, data: dict, confidence: str) -> dict:
    return {"agent": agent, "finding": summary, "data": data,
            "confidence": confidence, "timestamp": datetime.now().isoformat()}


def _decision(point: str, choice: str, reasoning: str, by: str) -> dict:
    return {"decision_point": point, "choice": choice,
            "reasoning": reasoning, "made_by": by,
            "timestamp": datetime.now().isoformat()}


def _conflict(src_a: str, src_b: str, desc: str, resolution: str) -> dict:
    return {"source_a": src_a, "source_b": src_b,
            "description": desc, "resolution": resolution,
            "timestamp": datetime.now().isoformat()}


def _prev_findings_text(state: SupportState) -> str:
    findings = state.get("findings", [])
    if not findings:
        return "None yet."
    return "\n".join(f"  [{f['agent']}] {f['finding']}" for f in findings)


def _done_agents(state: SupportState) -> list:
    """Return lowercase agent names already completed, without the 'Agent' suffix."""
    return [
        c.lower().replace("agent", "").strip()
        for c in state.get("completed_agents", [])
    ]


# ─────────────────────────────────────────────────────────────
# NODE 1 — ORCHESTRATOR  (the dynamic router — runs multiple times)
# ─────────────────────────────────────────────────────────────

ROUTER_SYSTEM = """You are the Orchestrator for AgentDesk SaaS customer support intelligence system.

You are called MULTIPLE TIMES during one investigation.
Each time, you see the customer query AND all findings gathered so far.
Your ONLY job: decide the single best NEXT action.

AVAILABLE AGENTS:
  account    → fetches plan, billing, seat count, account status from DB
  feature    → checks feature availability, setup docs, rate limits
  contract   → validates SLA compliance, contract entitlements, violations
  escalation → FINAL STEP: makes escalation decision and creates ticket if needed

RULES:
1. On the first call (no findings yet): pick the most relevant agent for the query.
   - If query is purely about a feature (dark mode, API, SSO etc.) → start with feature
   - If query mentions account, plan, billing, seats → start with account
   - If query mentions SLA, contract, waiting days → start with account first (need contract_id)
   - If no customer is selected (customer_id=null) → go straight to feature or escalation

2. On subsequent calls (you have findings): re-evaluate based on what you learned.
   - Did account reveal a suspended status? → go to escalation immediately
   - Did account reveal the plan? Does the query need feature validation? → go to feature
   - Is there an SLA/contract issue and you have contract_id now? → go to contract
   - Do you have enough to make the final decision? → go to escalation

3. Never call the same agent twice (list of completed agents is given).
4. escalation is always the LAST step — call it only when all needed investigation is done.
5. You do NOT need to call all agents — only the ones relevant to this query.
6. feature_hint must be exactly one of these names, or null:
   api_access, webhooks, sso, advanced_analytics, dark_mode, custom_roles,
   dedicated_support, priority_support, email_support, basic_dashboard, seats
7. If earlier messages are given, use them to understand a short follow-up question.
8. issue_date is when the problem started, as an ISO datetime worked out from "Today".
   Use null unless the customer states a date.

OUTPUT: Respond ONLY with valid JSON, no markdown:
{
  "next_agent": "feature",
  "reasoning": "Query is purely about dark mode setup — no account context needed.",
  "feature_hint": "dark_mode",
  "issue_date": null
}"""


def orchestrator_node(state: SupportState) -> dict:
    sid       = state["session_id"]
    iteration = state.get("iteration", 0)
    completed = state.get("completed_agents", [])
    done      = _done_agents(state)

    T.agent_start(sid, f"OrchestratorAgent[iter={iteration}]")
    t0 = time.time()

    # Available agents not yet called
    all_agents = ["account", "feature", "contract", "escalation"]
    available  = [a for a in all_agents if a not in done]

    findings_text = _prev_findings_text(state)
    conflicts_txt = _fmt(state.get("conflicts", [])) if state.get("conflicts") else "None"

    user_msg = (
        f"{_history_block(state)}"
        f"Today: {datetime.now().isoformat(timespec='minutes')}\n"
        f"Customer Query: \"{state['query']}\"\n"
        f"Customer ID: {state.get('customer_id') or 'NOT PROVIDED — anonymous query'}\n\n"
        f"=== INVESTIGATION STATUS ===\n"
        f"Iteration       : {iteration}\n"
        f"Completed agents: {completed if completed else 'none yet'}\n"
        f"Available agents: {available}\n\n"
        f"=== FINDINGS SO FAR ===\n"
        f"{findings_text}\n\n"
        f"=== CONFLICTS ===\n"
        f"{conflicts_txt}\n\n"
        f"=== ESCALATION SIGNALS ===\n"
        f"should_escalate : {state.get('should_escalate', False)}\n"
        f"escalation_reason: {state.get('escalation_reason') or 'None'}\n\n"
        f"Based on all of the above, what is the single best NEXT agent to call?\n"
        f"Remember: pick from available agents only: {available}"
    )

    parsed, ok = _ask(f"OrchestratorAgent[iter={iteration}]", RouterReply,
                      ROUTER_SYSTEM, user_msg, max_tokens=500)
    reasoning  = parsed.get("reasoning") or (
        "" if ok else "Router LLM unavailable — keyword routing used.")
    next_agent = str(parsed.get("next_agent") or "").lower().strip()

    # ── Validate: must be from available agents ────────────
    if next_agent not in available:
        # Smart fallback based on query context
        q = state["query"].lower()
        if "escalation" in available:
            if "account" in available and state.get("customer_id"):
                next_agent = "account"
            elif "feature" in available and any(
                w in q for w in ["feature","dark","api","analytic","sso","webhook","enable","how"]
            ):
                next_agent = "feature"
            elif "contract" in available and any(
                w in q for w in ["sla","contract","violation","days","waiting"]
            ):
                next_agent = "contract"
            else:
                next_agent = "escalation"
        else:
            next_agent = available[0] if available else "escalation"

    # ── Log decision ───────────────────────────────────────
    T.decision(
        sid, f"route[iter={iteration}]",
        next_agent, reasoning,
        f"OrchestratorAgent[iter={iteration}]"
    )
    T.agent_end(sid, f"OrchestratorAgent[iter={iteration}]", time.time() - t0, ok)

    update: dict = {
        "next_agent":   next_agent,
        "iteration":    iteration + 1,
        "feature_hint": parsed.get("feature_hint") or state.get("feature_hint"),
        "issue_date":   parsed.get("issue_date")    or state.get("issue_date"),
        "decisions": [_decision(
            f"route[iter={iteration}]", next_agent,
            reasoning, f"OrchestratorAgent[iter={iteration}]"
        )],
        "failed_agents": [] if ok else ["OrchestratorAgent"],
    }

    # First call: capture the initial reasoning for display
    if iteration == 0:
        update["plan_reasoning"] = reasoning
        update["complexity"]     = "high" if state.get("customer_id") else "low"

    return update


# ─────────────────────────────────────────────────────────────
# NODE 2 — ACCOUNT
# ─────────────────────────────────────────────────────────────

ACCOUNT_SYSTEM = """You are the Account Agent for AgentDesk SaaS customer support.
You have been given REAL data retrieved from the customer database.
Use ONLY this data — do not invent anything.

TASK:
1. Summarize the customer's plan, account status, seat usage, and enabled features.
2. Flag anomalies: seat overage, suspended status, failed billing, missing features.
3. State clearly how this data is relevant to the customer's query.

Respond ONLY with valid JSON, no markdown:
{
  "summary": "Clear paragraph using the actual data.",
  "plan": "starter",
  "status": "active",
  "seats_total": 10,
  "seats_used": 15,
  "anomalies": ["Seat overage: 15 used, 10 allowed"],
  "enabled_features": ["basic_dashboard"],
  "relevant_to_query": "...",
  "confidence": "high"
}"""


def account_node(state: SupportState) -> dict:
    sid = state["session_id"]
    cid = state.get("customer_id")

    if not cid:
        return {
            "findings": [_finding("AccountAgent",
                "No customer selected — running anonymous mode.", {}, "low")],
            "completed_agents": ["AccountAgent"],
        }

    T.agent_start(sid, "AccountAgent")
    t0 = time.time()

    customer = _safe(sid, "AccountAgent", _account_tools.lookup_customer,       cid, fallback={})
    billing  = _safe(sid, "AccountAgent", _account_tools.get_billing_history,   cid, fallback=[])
    status   = _safe(sid, "AccountAgent", _account_tools.check_account_status,  cid, fallback={})
    features = _safe(sid, "AccountAgent", _account_tools.list_enabled_features, cid, fallback=[])

    user_msg = (
        f"Customer Query: \"{state['query']}\"\n\n"
        f"=== REAL CUSTOMER DATA ===\n"
        f"Profile:\n{_fmt(customer)}\n\n"
        f"Status:\n{_fmt(status)}\n\n"
        f"Features: {_fmt(features)}\n\n"
        f"Recent Billing:\n{_fmt((billing or [])[:3])}\n\n"
        f"Analyze and return your JSON finding."
    )
    parsed, ok = _ask("AccountAgent", SpecialistReply, ACCOUNT_SYSTEM, user_msg)

    # The database is authoritative for plan and status, never the LLM's copy.
    plan               = (customer or {}).get("plan", "unknown")
    account_status_val = (status or {}).get("status", "unknown")

    summary    = parsed.get("summary") or (
        f"Plan: {plan}. Status: {account_status_val}. "
        f"Seats: {(status or {}).get('seats_used', '?')} of {(status or {}).get('seats', '?')} used."
        if customer else "No account record found for this customer ID.")
    confidence = parsed.get("confidence", "high")
    T.finding(sid, "AccountAgent", summary, confidence)

    should_escalate    = state.get("should_escalate", False)
    escalation_reason  = state.get("escalation_reason")
    extra_decisions    = []

    if account_status_val == "suspended":
        should_escalate   = True
        escalation_reason = "Account is suspended — requires Account Management."
        T.decision(sid, "adaptive_signal", "force_escalate",
                   escalation_reason, "AccountAgent")
        extra_decisions.append(_decision(
            "adaptive_signal", "force_escalate",
            escalation_reason, "AccountAgent"
        ))

    T.agent_end(sid, "AccountAgent", time.time() - t0, ok)

    return {
        "customer_plan":    plan,
        "account_status":   account_status_val,
        "contract_id":      (customer or {}).get("contract_id"),
        "should_escalate":  should_escalate,
        "escalation_reason": escalation_reason,
        "findings": [_finding("AccountAgent", summary, {
            "customer": customer, "status": status,
            "features": features, "billing": (billing or [])[:3],
            "analysis": parsed,
        }, confidence)],
        "decisions": extra_decisions,
        "completed_agents": ["AccountAgent"],
        "failed_agents": [] if ok else ["AccountAgent"],
    }


# ─────────────────────────────────────────────────────────────
# NODE 3 — FEATURE
# ─────────────────────────────────────────────────────────────

FEATURE_SYSTEM = """You are the Feature Agent for AgentDesk SaaS customer support.
You have been given REAL data from the feature database.
Use ONLY this data — do not invent anything.

TASK:
1. State whether the requested feature is available on the customer's plan.
   If the plan is "unknown", say which plans include it. Never say it is unavailable.
2. If available: give exact setup steps from the documentation.
3. If NOT available: state clearly which plan includes it, from available_by_plan.
   The only plans are starter, pro and enterprise.
4. Report any rate limits or caps exactly as in the data.
5. Flag documentation conflicts.

Respond ONLY with valid JSON, no markdown:
{
  "feature_available": false,
  "feature_name": "api_access",
  "current_plan": "starter",
  "required_plan": "pro",
  "setup_instructions": "...",
  "limits": "1000 calls/month on Pro",
  "documentation_note": "...",
  "summary": "Clear paragraph from actual data.",
  "confidence": "high"
}"""


def _api_limit(plan: dict) -> str:
    if not plan.get("api_access"):
        return "no API access"
    return str(plan.get("api_rate_limit") or "unlimited")


# Only a question about limits or documentation is about the wrong marketing claim
_LIMIT_QUESTION = re.compile(r"unlimited|limit|1[,.]?000|\bdocs?\b|documentation|marketing", re.I)


def feature_node(state: SupportState) -> dict:
    sid  = state["session_id"]
    plan = state.get("customer_plan") or "unknown"
    hint = _known_feature(state.get("feature_hint"), state["query"])

    T.agent_start(sid, "FeatureAgent")
    t0 = time.time()

    matrix = _safe(sid, "FeatureAgent", _feature_tools.get_feature_matrix, fallback={})
    doc    = _safe(sid, "FeatureAgent", _feature_tools.get_feature_documentation, hint, fallback={}) if hint and hint != "seats" else {}
    if not hint:
        config = {"message": "The question does not name a feature in the catalogue. "
                             "Do not say that a feature is unavailable."}
        limits = {}
    elif hint == "seats":
        config = {"message": "Seat limits by plan: " + ", ".join(
            f"{p} {f.get('seats_limit') or 'unlimited'}" for p, f in (matrix or {}).items()) + "."}
        limits = {}
    elif plan in (matrix or {}):
        config = _safe(sid, "FeatureAgent", _feature_tools.validate_configuration, hint, plan, fallback={})
        limits = _safe(sid, "FeatureAgent", _feature_tools.check_feature_limits, hint, plan, fallback={})
    else:
        # Plan not known: report every plan instead of claiming "not available".
        config = {"feature": hint, "message": "Customer plan is not known. Availability by plan is listed."}
        limits = {}
    if hint and hint != "seats":
        config = {**(config or {}), "available_by_plan": {
            p: bool(f.get(hint)) for p, f in (matrix or {}).items()}}


    user_msg = (
        f"Customer Query: \"{state['query']}\"\n"
        f"Customer Plan : {plan} | Feature: {hint or 'not identified'}\n\n"
        f"=== REAL FEATURE DATA ===\n"
        f"Plan matrix ({plan}):\n{_fmt((matrix or {}).get(plan, {}))}\n\n"
        f"Documentation:\n{_fmt(doc)}\n\n"
        f"Config validation:\n{_fmt(config)}\n\n"
        f"Limits:\n{_fmt(limits)}\n\n"
        f"Cross-plan reference:\n"
        + "".join(f"  {p}: API calls per month={_api_limit(f)}, seats={f.get('seats_limit') or 'unlimited'}\n"
                  for p, f in (matrix or {}).items()) + "\n"
        f"Previous findings:\n{_prev_findings_text(state)}\n\n"
        f"Analyze and return your JSON finding."
    )
    parsed, ok = _ask("FeatureAgent", SpecialistReply, FEATURE_SYSTEM, user_msg)

    summary    = parsed.get("summary") or " ".join(filter(None, [
        f"Feature: {hint or 'not identified'}.", (config or {}).get("message"),
        _fmt(config["available_by_plan"]) if "available_by_plan" in (config or {}) else None,
        f"Setup: {doc['setup']}" if (doc or {}).get("setup") else None]))
    confidence = parsed.get("confidence", "high")
    T.finding(sid, "FeatureAgent", summary, confidence)

    new_conflicts = []
    if hint == "api_access" and plan == "pro" and _LIMIT_QUESTION.search(state["query"]):
        note = (doc or {}).get("note", "") if isinstance(doc, dict) else ""
        if "1,000" in note or "1000" in note:
            c = _conflict(
                "marketing_documentation", "feature_matrix_database",
                "Marketing docs claim 'unlimited API calls' for Pro — actual limit is 1,000/month.",
                "Feature matrix (live system data) is authoritative. Docs are outdated.",
            )
            new_conflicts.append(c)
            T.conflict(sid, c["source_a"], c["source_b"],
                       c["description"], c["resolution"])

    T.agent_end(sid, "FeatureAgent", time.time() - t0, ok)

    return {
        "findings": [_finding("FeatureAgent", summary, {
            "feature": hint, "plan": plan,
            "available": parsed.get("feature_available"),
            "limits": parsed.get("limits"),
            "setup": parsed.get("setup_instructions"),
            "analysis": parsed,
        }, confidence)],
        "conflicts": new_conflicts,
        "completed_agents": ["FeatureAgent"],
        "failed_agents": [] if ok else ["FeatureAgent"],
    }


# ─────────────────────────────────────────────────────────────
# NODE 4 — CONTRACT
# ─────────────────────────────────────────────────────────────

CONTRACT_SYSTEM = """You are the Contract Agent for AgentDesk SaaS customer support.
You have been given REAL contract data from the contract database.
Use ONLY this data — do not invent anything.

TASK:
1. State the exact SLA hours guaranteed in this contract.
2. Calculate if the SLA was violated based on elapsed hours.
3. List features and seats included in the contract.
4. State any special terms or penalties.
5. Recommend escalation if violation confirmed.

Respond ONLY with valid JSON, no markdown:
{
  "contract_id": "CONTRACT-003",
  "sla_hours": 4,
  "sla_violated": true,
  "hours_elapsed": 243.5,
  "violation_severity": "critical",
  "contract_features": ["api_access"],
  "special_terms": "10% MRR credit per day",
  "escalation_recommended": true,
  "escalation_reason": "SLA violated by 239 hours.",
  "summary": "Clear paragraph from actual data.",
  "confidence": "high"
}"""


def contract_node(state: SupportState) -> dict:
    sid         = state["session_id"]
    contract_id = state.get("contract_id")

    if not contract_id:
        return {
            "findings": [_finding("ContractAgent",
                "No contract found for this customer.", {}, "low")],
            "completed_agents": ["ContractAgent"],
        }

    T.agent_start(sid, "ContractAgent")
    t0 = time.time()

    issue_date, date_source = _resolve_issue_date(state)
    contract = _safe(sid, "ContractAgent", _contract_tools.lookup_contract,       contract_id, fallback={})
    terms    = _safe(sid, "ContractAgent", _contract_tools.get_contract_terms,    contract_id, fallback={})
    features = _safe(sid, "ContractAgent", _contract_tools.get_included_features, contract_id, fallback=[])
    sla_check = {}
    if issue_date:
        sla_check = _safe(sid, "ContractAgent",
                          _contract_tools.validate_sla_compliance,
                          contract_id, issue_date, fallback={}) or {}

    user_msg = (
        f"Customer Query: \"{state['query']}\"\n"
        f"Contract ID: {contract_id}\n\n"
        f"=== REAL CONTRACT DATA ===\n"
        f"Contract:\n{_fmt(contract)}\n\n"
        f"Terms:\n{_fmt(terms)}\n\n"
        f"Included features: {_fmt(features)}\n\n"
        f"SLA check (issue_date={issue_date or 'not provided'}, source={date_source}):\n{_fmt(sla_check)}\n\n"
        f"Previous findings:\n{_prev_findings_text(state)}\n\n"
        f"Analyze and return your JSON finding."
    )
    parsed, ok = _ask("ContractAgent", ContractReply, CONTRACT_SYSTEM, user_msg)

    # Only a verified ticket or the customer's own words may force an escalation.
    sla_breach = None
    if sla_check.get("violated") and date_source != "model_extracted":
        sla_breach = {**sla_check, "source": date_source}

    summary    = parsed.get("summary") or (
        f"Contract {contract_id}: SLA {(terms or {}).get('sla_response_hours', '?')}h. "
        + (f"{sla_check['hours_elapsed']}h elapsed, violated: {sla_check['violated']}."
           if sla_check else "No issue date, so SLA compliance was not checked."))
    confidence = parsed.get("confidence", "high")
    T.finding(sid, "ContractAgent", summary, confidence)

    should_escalate   = state.get("should_escalate", False)
    escalation_reason = state.get("escalation_reason")
    extra_decisions   = []

    if parsed.get("escalation_recommended"):
        should_escalate   = True
        escalation_reason = parsed.get("escalation_reason", "Contract violation detected.")
        T.decision(sid, "escalation_signal", "escalate",
                   escalation_reason, "ContractAgent")
        extra_decisions.append(_decision(
            "escalation_signal", "escalate",
            escalation_reason, "ContractAgent"
        ))

    T.agent_end(sid, "ContractAgent", time.time() - t0, ok)

    return {
        "findings": [_finding("ContractAgent", summary, {
            "contract": contract, "terms": terms,
            "features": features, "sla_check": sla_check,
            "analysis": parsed,
        }, confidence)],
        "decisions":          extra_decisions,
        "should_escalate":   should_escalate,
        "escalation_reason": escalation_reason,
        "sla_breach":        sla_breach,
        "completed_agents":  ["ContractAgent"],
        "failed_agents":     [] if ok else ["ContractAgent"],
    }


# ─────────────────────────────────────────────────────────────
# NODE 5 — ESCALATION
# ─────────────────────────────────────────────────────────────

ESCALATION_SYSTEM = """You are the Escalation Agent for AgentDesk SaaS customer support.
Review all prior agent findings and make the FINAL escalation decision.

ESCALATION TRIGGERS:
- SLA violation confirmed           → YES, P1, Customer Success
- Account suspended                 → YES, P1, Account Management
- Revenue impact stated ($/day)     → YES, P1, Customer Success
- Product bug confirmed             → YES, P2, Engineering
- Billing failure or dispute        → YES, P2, Finance
- Onboarding 10+ users              → YES, P2, Onboarding
- Needs more seats than the account has, or already uses more than it has
  (only when the customer asks about seats, users or licences) → YES, P2, Onboarding
- Our documentation gave the customer wrong information (see CONFLICTS)
                                    → YES, P3, Product (issue_type documentation_error)
- Simple feature question           → NO escalation
- Plan upgrade needed               → NO escalation

Respond ONLY with valid JSON, no markdown:
{
  "should_escalate": false,
  "priority": null,
  "team": null,
  "issue_type": "sla_violation|billing_dispute|technical_bug|account_suspension|feature_request|general_inquiry|onboarding|documentation_error",
  "reason": "Why this decision, referencing specific findings.",
  "customer_message": "Warm, helpful message for the customer.",
  "confidence": "high"
}"""


def escalation_node(state: SupportState) -> dict:
    sid = state["session_id"]
    T.agent_start(sid, "EscalationAgent")
    t0  = time.time()

    findings_text = _prev_findings_text(state)
    conflicts_txt = _fmt(state.get("conflicts", [])) if state.get("conflicts") else "None"
    decisions_txt = _fmt([
        {k: v for k, v in d.items() if k != "timestamp"}
        for d in state.get("decisions", [])
    ])

    user_msg = (
        f"Customer Query: \"{state['query']}\"\n\n"
        f"=== ALL FINDINGS ===\n{findings_text}\n\n"
        f"=== CONFLICTS ===\n{conflicts_txt}\n\n"
        f"=== PRIOR DECISIONS ===\n{decisions_txt}\n\n"
        f"Escalation signals:\n"
        f"  should_escalate: {state.get('should_escalate', False)}\n"
        f"  reason: {state.get('escalation_reason') or 'None'}\n\n"
        f"Make the final escalation decision."
    )
    parsed, ok = _ask("EscalationAgent", EscalationReply, ESCALATION_SYSTEM, user_msg)

    mandatory = _mandatory_escalation(state)
    if mandatory:
        issue_type, reason = mandatory
        parsed = {**parsed, "should_escalate": True, "issue_type": issue_type,
                  "reason": reason, "priority": None}
    elif not ok:
        parsed = {"should_escalate": True, "issue_type": "default", "confidence": "low",
                  "reason": "Automatic escalation decision unavailable — needs human review."}

    ticket_data = None
    if parsed.get("should_escalate"):
        issue_type = parsed.get("issue_type") or "general_inquiry"
        routing = _safe(sid, "EscalationAgent",
                        _escalation_tools.get_escalation_routing, issue_type,
                        fallback={"team": "Support Tier 2", "priority": "P2"})
        priority = parsed.get("priority")
        if priority not in VALID_PRIORITIES:
            priority = routing["priority"]
        ticket = _safe(sid, "EscalationAgent",
                       _escalation_tools.create_escalation_ticket,
                       parsed.get("reason") or "Escalation required",
                       priority,
                       {"session_id": sid, "customer_id": state.get("customer_id"),
                        "query": state["query"]},
                       routing["team"],
                       fallback=None)
        if ticket:
            ticket_data = ticket
            _safe(sid, "EscalationAgent",
                  _escalation_tools.notify_support_team, ticket["ticket_id"], fallback=None)
            T.escalation(sid, ticket["ticket_id"],
                         priority,
                         parsed.get("reason") or "",
                         routing["team"])

    decision_str = "escalate" if parsed.get("should_escalate") else "resolve"
    T.finding(sid, "EscalationAgent",
              f"Decision: {decision_str.upper()} — {parsed.get('reason', '')}",
              parsed.get("confidence", "high"))
    T.decision(sid, "final_escalation", decision_str,
               parsed.get("reason", ""), "EscalationAgent")
    T.agent_end(sid, "EscalationAgent", time.time() - t0, ok)

    return {
        "should_escalate":   parsed.get("should_escalate", False),
        "escalation_ticket": ticket_data,
        "escalation_reason": parsed.get("reason", ""),
        "findings": [_finding("EscalationAgent",
                               f"Decision: {decision_str.upper()} — {parsed.get('reason','')}",
                               {"decision": parsed, "ticket": ticket_data},
                               parsed.get("confidence", "high"))],
        "decisions": [_decision("final_escalation", decision_str,
                                parsed.get("reason", ""), "EscalationAgent")],
        "completed_agents": ["EscalationAgent"],
        "failed_agents": [] if ok else ["EscalationAgent"],
    }


# ─────────────────────────────────────────────────────────────
# NODE 6 — SYNTHESIS
# ─────────────────────────────────────────────────────────────

SYNTHESIS_SYSTEM = """You are writing the final reply to a customer support query for AgentDesk SaaS.

You have verified findings from multiple specialist agents.
Write a response that:
1. Directly and clearly answers what the customer asked.
2. Uses the EXACT data from findings (plan names, limits, steps).
3. If a data conflict was found — state the CORRECT information clearly.
4. Gives concrete, actionable next steps.
5. If escalated — mention the ticket ID and what happens next.
6. Do NOT mention agent names or internal systems.
7. Be warm, professional, and concise.
8. Greet the customer by the given name. If no name is given, use a greeting without a name.
9. Never write placeholders in square brackets. Sign as "AgentDesk Support".
10. The only plans are Starter, Pro and Enterprise. Never name another plan.
11. Promise only what the findings support. Do not invent prices, dates or credits.
12. Name an app page, menu or button only if it is in "App pages that exist". For anything
    without a page, ask the customer to reply to this message, or refer to the ticket. Do not talk
    about missing pages, unless the customer asks where to find one.

Write ONLY the customer-facing message — no JSON, no headers."""


def _only_real_pages(reply: str, docs: list[dict], state: SupportState, user_msg: str) -> str:
    """Ask once for a rewrite if the reply names pages that do not exist, then cut what is left."""
    name, ticket, query = state.get("customer_name"), state.get("escalation_ticket"), state["query"]
    invented = invented_pages(reply, docs, query)
    if not invented:
        return reply
    logger.warning(f"[synthesis] Reply named pages that do not exist: {invented}")
    try:
        raw, *_ = chat(SYNTHESIS_SYSTEM, (
            f"{user_msg}\n\nYour draft:\n{reply}\n\n"
            f"These pages do not exist: {'; '.join(invented)}. Rewrite the draft without them. "
            f"Do not describe other pages, icons or buttons instead: ask the customer to reply to this message."), max_tokens=800)
        reply = _clean_reply(raw or "", name, ticket) or reply
    except Exception as e:
        logger.error(f"[synthesis] Rewrite failed: {e}")
    reply = without_invented_pages(reply, docs, query)
    if not reply:
        raise ValueError("the reply only named pages that do not exist")
    return _clean_reply(reply, name, ticket)


def synthesis_node(state: SupportState) -> dict:
    sid = state["session_id"]
    T.agent_start(sid, "OrchestratorAgent[synthesis]")
    t0  = time.time()

    findings_text  = _prev_findings_text(state)
    conflicts_text = _fmt(state.get("conflicts", [])) if state.get("conflicts") else "None"
    ticket         = state.get("escalation_ticket")
    ticket_info    = (f"Escalation ticket: {ticket['ticket_id']}, "
                      f"Priority: {ticket.get('priority')}")  if ticket else "No ticket."
    docs  = _safe(sid, "SynthesisAgent", _feature_tools.list_documentation, fallback=[])
    pages = "\n".join(f"- {d['name']}: {d['setup']}" for d in docs) or "None"
    pages += "\n- Upgrades, billing, seats, usage: no page. Our team does this when the customer replies to this message."

    user_msg = (
        f"{_history_block(state)}"
        f"Customer name: {state.get('customer_name') or 'not known'}\n"
        f"Customer Query: \"{state['query']}\"\n\n"
        f"Agent findings:\n{findings_text}\n\n"
        f"Conflicts resolved:\n{conflicts_text}\n\n"
        f"Escalation: {'YES — ' + (state.get('escalation_reason') or '') if state.get('should_escalate') else 'NO'}\n"
        f"{ticket_info}\n\n"
        f"App pages that exist:\n{pages}\n\n"
        f"Write the final customer-facing support response."
    )
    response = ""
    try:
        raw, *_ = chat(SYNTHESIS_SYSTEM, user_msg, max_tokens=800)
        reply = _clean_reply(raw or "", state.get("customer_name"), ticket)
        if not reply:
            raise ValueError("the reply was empty")
        response = _only_real_pages(reply, docs, state, user_msg) if docs else reply
    except Exception as e:
        logger.error(f"[synthesis] LLM call failed: {e}")
        note_failure(e)
    ok = bool(response)
    if not ok:
        response = (
            f"Thank you for contacting us. Your case has been passed to our support team. "
            f"Your ticket ID is {ticket['ticket_id']}." if ticket else
            "Thank you for contacting us. We couldn't prepare a full answer right now. "
            "Please try again in a few minutes.")
    T.agent_end(sid, "OrchestratorAgent[synthesis]", time.time() - t0, ok)

    return {"final_response": response,
            "failed_agents": [] if ok else ["SynthesisAgent"]}


# ─────────────────────────────────────────────────────────────
# NODE 7 — GUARDRAILS
# ─────────────────────────────────────────────────────────────

def guardrails_node(state: SupportState) -> dict:
    """
    Gateway security check. Runs pre-execution on every query.
    If flagged, escalates to Security P1 and ends the run.
    If the check itself fails, the query is stopped too (fail closed).
    """
    from monitoring.guardrails import GuardrailEngine
    
    sid = state["session_id"]
    query = state["query"]
    
    T.agent_start(sid, "GuardrailsAgent")
    t0 = time.time()
    
    guard_res = GuardrailEngine.check_query(query, state.get("history", ""))
    
    available = guard_res["available"]
    T.agent_end(sid, "GuardrailsAgent", time.time() - t0, available)

    if not available:
        reason = "Security check unavailable — query was not processed."
        T.decision(sid, "input_guardrail", "stopped", reason, "GuardrailsAgent")
        return {
            "final_response": GUARDRAIL_UNAVAILABLE_MESSAGE,
            "decisions": [_decision("input_guardrail", "stopped", reason, "GuardrailsAgent")],
            "completed_agents": ["GuardrailsAgent"],
            "failed_agents": ["GuardrailsAgent"],
        }

    if not guard_res["is_safe"]:
        violation = guard_res["violated_category"]
        reason = guard_res["reasoning"]
        
        # Log finding and decision metadata to state
        finding = _finding(
            "GuardrailsAgent",
            f"Security violation detected: {violation}. Reasoning: {reason}",
            {"violated_category": violation}, "high")
        decision = _decision(
            "input_guardrail", "unsafe_block",
            f"Query flagged for {violation}: {reason}", "GuardrailsAgent")
        
        ticket = _safe(sid, "GuardrailsAgent", _escalation_tools.create_escalation_ticket,
                       f"Input Guardrail Blocked (Category: {violation}). Details: {reason}", "P1",
                       {"session_id": sid, "customer_id": state.get("customer_id"), "query": query},
                       "Security Compliance", "SEC")

        # Log to tracer
        T.decision(sid, "input_guardrail", "unsafe_block", f"Flagged for {violation}", "GuardrailsAgent")
        
        return {
            "final_response": GUARDRAIL_BLOCKED_MESSAGE,
            "should_escalate": True,
            "escalation_reason": f"Security Guardrails Blocked (Category: {violation})",
            "escalation_ticket": ticket,
            "findings": [finding],
            "decisions": [decision],
            "completed_agents": ["GuardrailsAgent"],
        }
        
    return {}

