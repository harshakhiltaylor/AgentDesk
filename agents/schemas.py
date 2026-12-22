"""
schemas.py
----------
The JSON each agent must return. A reply that does not fit counts as a failed
LLM call, so the agent uses its fallback instead of passing bad data on.
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, field_validator


class Reply(BaseModel):
    model_config = ConfigDict(extra="allow")


class RouterReply(Reply):
    next_agent: Optional[str] = None
    reasoning: str = ""
    feature_hint: Optional[str] = None
    issue_date: Optional[str] = None


class SpecialistReply(Reply):
    summary: str
    confidence: Literal["high", "medium", "low"] = "high"

    @field_validator("confidence", mode="before")
    @classmethod
    def _known_level(cls, value):
        value = str(value).lower()
        return value if value in ("high", "medium", "low") else "medium"


class ContractReply(SpecialistReply):
    escalation_recommended: bool = False
    escalation_reason: Optional[str] = None


class EscalationReply(Reply):
    should_escalate: bool
    issue_type: Optional[str] = None
    priority: Optional[str] = None
    reason: str = ""
