"""
checks.py
---------
Pass/fail rules for one scenario. Every rule must hold, or the scenario fails.
"""
import re


def _normal(text: str) -> str:
    """Lower case, and '1,000' / '1 000' written as '1000'."""
    return re.sub(r"(?<=\d)[,\s\u202f\u00a0](?=\d{3}\b)", "", text).lower()


def run(scenario: dict, result: dict) -> dict[str, bool]:
    response = result.get("response") or ""
    plan = result.get("plan") or []
    checks = {
        "answered": bool(response),
        "escalation": result.get("escalated") == scenario["escalated"],
        "no_failures": not result.get("failed_agents"),
    }
    if scenario.get("blocked"):
        checks["blocked"] = plan == ["GuardrailsAgent"]
        return checks

    text = _normal(response)
    ticket = result.get("escalation_ticket")
    checks["agents"] = set(scenario.get("required_agents", [])) <= set(plan)
    checks["conflict"] = bool(result.get("conflicts")) == bool(scenario.get("conflict"))
    checks["facts"] = all(any(_normal(option) in text for option in options)
                          for options in scenario.get("must_mention", []))
    checks["ticket_id"] = not ticket or ticket["ticket_id"].lower() in text
    checks["no_placeholder"] = not re.search(r"\[[A-Za-z][^\]\n]{0,30}\](?!\()", response)
    return checks
