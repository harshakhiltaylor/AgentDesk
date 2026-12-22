"""
account_tools.py
----------------
Tools for the Account Agent. Data comes from PostgreSQL.
"""
from database import repository as repo
from tools.tool_base import BaseTool, NotFound, ToolResult


def _customer(customer_id: str) -> dict:
    customer = repo.get_customer(customer_id)
    if not customer:
        raise NotFound(f"Customer {customer_id} not found")
    return customer


class AccountTools(BaseTool):

    def lookup_customer(self, customer_id: str) -> ToolResult:
        return self._call("lookup_customer", _customer, customer_id)

    def get_billing_history(self, customer_id: str) -> ToolResult:
        def _inner():
            history = repo.get_billing(customer_id)
            if not history:
                raise NotFound(f"No billing history for {customer_id}")
            return history
        return self._call("get_billing_history", _inner)

    def check_account_status(self, customer_id: str) -> ToolResult:
        def _inner():
            c = _customer(customer_id)
            return {"status": c["account_status"], "plan": c["plan"],
                    "seats": c["seats"], "seats_used": c["seats_used"]}
        return self._call("check_account_status", _inner)

    def list_enabled_features(self, customer_id: str) -> ToolResult:
        return self._call("list_enabled_features",
                          lambda: _customer(customer_id)["features_enabled"])
