"""
contract_tools.py
-----------------
Tools for the Contract Agent. Data comes from PostgreSQL.
"""
from datetime import datetime

from database import repository as repo
from tools.tool_base import BaseTool, NotFound, ToolResult


class ContractTools(BaseTool):

    def lookup_contract(self, contract_id: str) -> ToolResult:
        def _inner():
            contract = repo.get_contract(contract_id)
            if not contract:
                raise NotFound(f"Contract {contract_id} not found")
            return contract
        return self._call("lookup_contract", _inner)

    def get_contract_terms(self, contract_id: str) -> ToolResult:
        def _inner():
            contract = repo.get_contract(contract_id)
            if not contract:
                raise NotFound(f"Contract {contract_id} not found")
            return {
                "sla_response_hours": contract["sla_response_hours"],
                "special_terms": contract.get("special_terms"),
                "start_date": contract["start_date"],
                "end_date": contract["end_date"],
            }
        return self._call("get_contract_terms", _inner)

    def validate_sla_compliance(self, contract_id: str, issue_date: str) -> ToolResult:
        def _inner():
            contract = repo.get_contract(contract_id)
            if not contract:
                raise NotFound(f"Contract {contract_id} not found")
            sla_hours = contract["sla_response_hours"]
            try:
                issue_dt = datetime.fromisoformat(issue_date)
                now = datetime.now()
                hours_elapsed = (now - issue_dt).total_seconds() / 3600
                violated = hours_elapsed > sla_hours
                return {
                    "contract_id": contract_id,
                    "sla_hours": sla_hours,
                    "hours_elapsed": round(hours_elapsed, 1),
                    "violated": violated,
                    "severity": "critical" if violated and sla_hours <= 4 else ("high" if violated else "ok"),
                }
            except Exception as e:
                raise ValueError(f"Invalid issue_date format: {e}")
        return self._call("validate_sla_compliance", _inner)

    def get_unanswered_ticket(self, customer_id: str) -> ToolResult:
        """Oldest open ticket still waiting for a first response, or None."""
        return self._call("get_unanswered_ticket", repo.get_unanswered_ticket, customer_id)

    def get_included_features(self, contract_id: str) -> ToolResult:
        def _inner():
            contract = repo.get_contract(contract_id)
            if not contract:
                raise NotFound(f"Contract {contract_id} not found")
            return contract.get("included_features", [])
        return self._call("get_included_features", _inner)
