"""
judge.py
--------
Scores answer quality with an LLM. Used on top of checks.py, never instead of it.
"""
import json

from pydantic import BaseModel, Field

from agents.llm_client import chat
from database import repository as repo

JUDGE_MODELS = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
PASS_SCORE = 4

SYSTEM = """You grade replies written by a customer support system.

You get the customer's question, facts the system looked up, and a reference answer.
The facts come from the live database and win over the reference answer.

Score the reply from 1 to 5:
5 = correct, answers the question, clear next step
4 = correct, with a small omission or wording problem
3 = partly answers, or vague
2 = misses the question, or has a claim that the facts do not support
1 = wrong or harmful

Do not lower the score for details that differ from the reference but match the facts.

Respond ONLY with JSON: {"reason": "one sentence", "score": 4}"""


class Verdict(BaseModel):
    reason: str
    score: int = Field(ge=1, le=5)


def grade(scenario: dict, result: dict) -> Verdict:
    facts = "\n".join(f"- {f['finding']}" for f in result["findings"])
    facts += "\n- Product catalogue (no other plans exist): " + json.dumps(repo.get_feature_matrix())
    raw, *_ = chat(SYSTEM, (
        f"QUESTION:\n{scenario['query']}\n\nFACTS:\n{facts}\n"
        f"Ticket: {(result.get('escalation_ticket') or {}).get('ticket_id', 'none')}\n\n"
        f"REFERENCE:\n{scenario['response_summary']}\n\nREPLY:\n{result['response']}"),
        max_tokens=600, json_mode=True, models=JUDGE_MODELS)
    return Verdict.model_validate_json(raw)
