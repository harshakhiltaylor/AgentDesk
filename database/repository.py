"""
repository.py
-------------
Every SQL query the app runs. Returns plain dicts that are ready for JSON.
"""
from datetime import date
from decimal import Decimal

from psycopg.types.json import Jsonb

from database.db import execute, query


def _plain(row: dict) -> dict:
    return {k: v.isoformat() if isinstance(v, date)      # datetime is a date too
            else float(v) if isinstance(v, Decimal) else v
            for k, v in row.items()}


def _one(rows: list[dict]) -> dict | None:
    return _plain(rows[0]) if rows else None


# ── Customers, contracts, billing ─────────────────────────────

_CUSTOMER = "SELECT c.*, k.contract_id FROM customers c LEFT JOIN contracts k USING (customer_id)"


def get_customer(customer_id: str) -> dict | None:
    return _one(query(f"{_CUSTOMER} WHERE c.customer_id = %s", (customer_id,)))


def list_customers() -> list[dict]:
    return [_plain(r) for r in query(f"{_CUSTOMER} ORDER BY c.customer_id")]


def get_contract(contract_id: str) -> dict | None:
    return _one(query("SELECT * FROM contracts WHERE contract_id = %s", (contract_id,)))


def get_billing(customer_id: str) -> list[dict]:
    return [_plain(r) for r in query(
        "SELECT date, amount, status, invoice FROM billing_history "
        "WHERE customer_id = %s ORDER BY date DESC", (customer_id,))]


def get_unanswered_ticket(customer_id: str) -> dict | None:
    """Oldest open ticket still waiting for a first response."""
    return _one(query(
        "SELECT * FROM support_tickets WHERE customer_id = %s AND status = 'open' "
        "AND last_response_at IS NULL ORDER BY created_at LIMIT 1", (customer_id,)))


# ── Product catalogue ─────────────────────────────────────────

def get_feature_matrix() -> dict[str, dict]:
    return {r["name"]: {**r["features"], "api_rate_limit": r["api_rate_limit"],
                        "seats_limit": r["seats_limit"]}
            for r in query("SELECT * FROM plans")}


def list_feature_docs() -> list[dict]:
    return query("SELECT feature, name, description, setup, plans, note FROM feature_docs ORDER BY name")


def get_feature_doc(feature: str) -> dict | None:
    return _one(query("SELECT name, description, setup, plans, note FROM feature_docs "
                      "WHERE feature = %s", (feature,)))


# ── Escalation tickets ────────────────────────────────────────

def save_escalation(ticket: dict) -> None:
    execute("INSERT INTO escalation_tickets "
            "(ticket_id, reason, priority, team, status, context, created_at) "
            "VALUES (%(ticket_id)s, %(reason)s, %(priority)s, %(team)s, %(status)s, "
            "%(context)s, %(created_at)s)",
            {**ticket, "context": Jsonb(ticket.get("context") or {})})


def get_escalation(ticket_id: str) -> dict | None:
    return _one(query("SELECT * FROM escalation_tickets WHERE ticket_id = %s", (ticket_id,)))


def list_escalations(limit: int = 100) -> list[dict]:
    return [_plain(r) for r in query(
        "SELECT * FROM escalation_tickets ORDER BY created_at DESC LIMIT %s", (limit,))]


def delete_escalation(ticket_id: str) -> None:
    execute("DELETE FROM escalation_tickets WHERE ticket_id = %s", (ticket_id,))


# ── Conversation memory ───────────────────────────────────────

def add_turn(conversation_id: str, customer_id: str | None, user_query: str, response: str) -> None:
    execute("INSERT INTO conversation_turns (conversation_id, customer_id, query, response) "
            "VALUES (%s, %s, %s, %s)", (conversation_id, customer_id, user_query, response))


def recent_turns(conversation_id: str, customer_id: str | None, limit: int = 3) -> list[dict]:
    """Oldest first. The customer must match, so history never crosses customers."""
    rows = query("SELECT query, response FROM conversation_turns WHERE conversation_id = %s "
                 "AND customer_id IS NOT DISTINCT FROM %s ORDER BY id DESC LIMIT %s",
                 (conversation_id, customer_id, limit))
    return rows[::-1]


def clear_conversations() -> None:
    execute("DELETE FROM conversation_turns")


# ── Trace events ──────────────────────────────────────────────

def add_event(session: str, event: str, data: dict) -> None:
    execute("INSERT INTO trace_events (session, event, data) VALUES (%s, %s, %s)",
            (session, event, Jsonb(data)))


def list_events(session: str | None = None, limit: int = 1000) -> list[dict]:
    """Newest `limit` events, oldest first."""
    rows = query("SELECT ts, session, event, data FROM trace_events "
                 "WHERE %(s)s::text IS NULL OR session = %(s)s ORDER BY id DESC LIMIT %(n)s",
                 {"s": session, "n": limit})
    return [_plain(r) for r in reversed(rows)]


def trim_events(keep: int = 20_000) -> None:
    execute("DELETE FROM trace_events WHERE id <= "
            "(SELECT id FROM trace_events ORDER BY id DESC OFFSET %s LIMIT 1)", (keep,))


def clear_events() -> None:
    execute("DELETE FROM trace_events")
