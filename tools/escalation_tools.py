"""
escalation_tools.py
-------------------
Tools for the Escalation Agent. Tickets are stored in PostgreSQL.
"""
import uuid
from datetime import datetime

from database import repository as repo
from tools.tool_base import BaseTool, NotFound, ToolResult

ROUTING_TABLE = {
    "sla_violation":      {"team": "Customer Success", "priority": "P1"},
    "billing_dispute":    {"team": "Finance",           "priority": "P2"},
    "technical_bug":      {"team": "Engineering",       "priority": "P2"},
    "account_suspension": {"team": "Account Management","priority": "P1"},
    "feature_request":    {"team": "Product",           "priority": "P3"},
    "general_inquiry":    {"team": "Support Tier 1",    "priority": "P3"},
    "documentation_error":{"team": "Product",          "priority": "P3"},
    "unknown_customer":   {"team": "Support Tier 2",   "priority": "P2"},
    "security":           {"team": "Security Compliance", "priority": "P1"},
    "onboarding":         {"team": "Onboarding",        "priority": "P2"},
    "default":            {"team": "Support Tier 2",    "priority": "P2"},
}


class EscalationTools(BaseTool):

    def create_escalation_ticket(self, reason: str, priority: str, context: dict,
                                 team: str = "Support Tier 2",
                                 prefix: str = "ESC") -> ToolResult:
        def _inner():
            ticket_id = f"{prefix}-{uuid.uuid4().hex[:6].upper()}"
            ticket = {
                "ticket_id": ticket_id,
                "reason": reason,
                "priority": priority,
                "team": team,
                "context": context,
                "created_at": datetime.now().isoformat(),
                "status": "open",
            }
            repo.save_escalation(ticket)
            return ticket
        return self._call("create_escalation_ticket", _inner)

    def get_escalation_routing(self, issue_type: str) -> ToolResult:
        def _inner():
            route = ROUTING_TABLE.get(issue_type, ROUTING_TABLE["default"])
            return {"issue_type": issue_type, **route}
        return self._call("get_escalation_routing", _inner)

    def notify_support_team(self, ticket_id: str) -> ToolResult:
        """No Slack or email account is connected, so this only confirms the ticket exists."""
        def _inner():
            if not repo.get_escalation(ticket_id):
                raise NotFound(f"Ticket {ticket_id} not found")
            return {"notified": False, "simulated": True, "ticket_id": ticket_id}
        return self._call("notify_support_team", _inner)
