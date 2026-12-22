"""
llm_client.py
-------------
Groq client wrapper with multi-model fallback chain for high resiliency.
Uses OpenAI-compatible SDK endpoint.
"""
import os, time
from contextvars import ContextVar
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

from openai import (
    APIConnectionError, APIStatusError, AuthenticationError, OpenAI, PermissionDeniedError, RateLimitError,
)

import monitoring.tracer as T

_key = os.getenv("GROQ_API_KEY", "")
if not _key:
    import sys
    print("\n  \033[31m\033[1m❌  GROQ_API_KEY missing!\033[0m")
    print("  \033[33m  1. Create AgentDesk/.env\033[0m")
    print("  \033[33m  2. Add: GROQ_API_KEY=gsk_your_key\033[0m")
    print("  \033[33m  3. Free key: https://console.groq.com/keys\033[0m\n")
    sys.exit(1)

groq = OpenAI(api_key=_key, base_url="https://api.groq.com/openai/v1",
              max_retries=0, timeout=30)   # chat() below does the retries

# Order of fallback models
MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]

# Longest wait when every model is rate limited, in seconds
MAX_WAIT = 20


# Causes of failed LLM calls in the current run. run_investigation() sets a new list for each run.
failure_causes: ContextVar[list | None] = ContextVar("failure_causes", default=None)


def failure_cause(error: Exception) -> str:
    """A code for the user interface. The error text itself holds account details, so it stays in the log."""
    text = str(error).lower()
    if isinstance(error, RateLimitError):
        return "daily_limit" if "per day" in text else "rate_limit"
    if isinstance(error, (AuthenticationError, PermissionDeniedError)):
        return "bad_key"
    if isinstance(error, APIConnectionError):   # includes timeouts
        return "unreachable"
    if isinstance(error, APIStatusError) and error.status_code >= 500:
        return "provider_down"
    if isinstance(error, ValueError) or "json_validate_failed" in text:
        return "bad_reply"
    return "other"


def note_failure(error: Exception) -> None:
    causes, cause = failure_causes.get(), failure_cause(error)
    if causes is not None and cause not in causes:
        causes.append(cause)


def _retry_after(error: Exception) -> float:
    headers = getattr(getattr(error, "response", None), "headers", None) or {}
    try:
        return float(headers.get("retry-after", MAX_WAIT))
    except ValueError:
        return MAX_WAIT


def chat(system: str, user: str, max_tokens: int = 1024, retries: int = 2, json_mode: bool = False,
         models: list[str] | None = None) -> tuple[str, int, int, float]:
    """
    Call Groq. A rate-limited model is skipped at once; other errors are retried first.
    If every model is rate limited, waits once (up to MAX_WAIT) and tries again.
    Returns (content, prompt_tokens, completion_tokens, latency_ms).
    """
    models = models or MODELS
    for final_round in (False, True):
        waits, last_err = [], None
        for model_name in models:
            for attempt in range(retries + 1):
                try:
                    return _call(model_name, system, user, max_tokens, json_mode)
                except Exception as e:
                    last_err = e
                    if "rate_limit" in str(e).lower() or "429" in str(e):
                        print(f"⚠️ Groq rate limit hit for '{model_name}'. Trying the next model...")
                        waits.append(_retry_after(e))
                        break
                    if attempt < retries:
                        time.sleep(1.5 ** attempt)
        if final_round or len(waits) < len(models) or min(waits) > MAX_WAIT:
            raise last_err
        time.sleep(min(waits))


def _call(model: str, system: str, user: str, max_tokens: int, json_mode: bool):
    kwargs = {
        "model": model,
        "max_tokens": max_tokens,
        # Reasoning tokens count towards max_tokens, so keep them low
        "reasoning_effort": "low",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    started = time.time()
    with T.llm_span(model, system, user, max_tokens):
        resp    = groq.chat.completions.create(**kwargs)
        latency = (time.time() - started) * 1000
        content = resp.choices[0].message.content
        p_tok   = getattr(resp.usage, "prompt_tokens",     0)
        c_tok   = getattr(resp.usage, "completion_tokens", 0)
        T.llm_call(model, p_tok, c_tok, latency, content or "")
    return content, p_tok, c_tok, latency
