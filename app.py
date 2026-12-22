"""
app.py — AgentDesk FastAPI backend

  python app.py          http://localhost:5001   (API docs: /docs)
"""
import asyncio
import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from typing import Annotated

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

logging.basicConfig(level=logging.INFO,
    format="  %(asctime)s.%(msecs)03d  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S", stream=sys.stdout)

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, StringConstraints
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from agents.graph import run_investigation
from agents.llm_client import MODELS
from database import db, repository as repo
from monitoring.telemetry import configure_exporters
from security import BodySizeLimit, RateLimiter, client_address, require_admin

SERVER_ERROR = "Something went wrong on our side. Please try again."
LOCAL_SITES = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"


@asynccontextmanager
async def lifespan(_: FastAPI):
    trace_endpoint = configure_exporters()
    await run_in_threadpool(db.setup)
    _banner(trace_endpoint)
    yield


app = FastAPI(title="AgentDesk", version="3.0.0", lifespan=lifespan)
app.add_middleware(BodySizeLimit, max_bytes=64 * 1024)
# Added last, so it runs first and error replies carry the CORS headers too
app.add_middleware(
    CORSMiddleware, allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"],
    allow_origins=[o.strip() for o in (os.getenv("ALLOWED_ORIGINS") or LOCAL_SITES).split(",") if o.strip()])

per_client = RateLimiter(int(os.getenv("RATE_LIMIT_PER_MINUTE") or 10), 60)
per_day    = RateLimiter(int(os.getenv("RATE_LIMIT_PER_DAY") or 500), 86_400)


def _banner(trace_endpoint: str | None):
    c="\033[36m"; b="\033[1m"; r="\033[0m"
    print(f"\n  {c}{'━'*60}{r}", flush=True)
    print(f"  {c}{b}  🤖  AgentDesk (Agent Days) — LangGraph + Groq + OpenTelemetry{r}", flush=True)
    print(f"  {c}  Stack    : FastAPI · LangGraph · {MODELS[0]} · PostgreSQL{r}", flush=True)
    print(f"  {c}  Traces   : {trace_endpoint or 'off (OTEL_EXPORTER_OTLP_ENDPOINT not set)'}{r}", flush=True)
    print(f"  {c}{'━'*60}{r}\n", flush=True)


# ── Errors: always {"error": "..."} ───────────────────────────

@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, e: StarletteHTTPException):
    return JSONResponse({"error": str(e.detail)}, e.status_code, headers=e.headers)

@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, e: RequestValidationError):
    first = e.errors()[0]
    field = ".".join(str(part) for part in first["loc"][1:])
    return JSONResponse({"error": f"{field}: {first['msg']}" if field else first["msg"]}, 400)

@app.exception_handler(Exception)
async def unexpected_error(_: Request, __: Exception):
    return JSONResponse({"error": SERVER_ERROR}, 500)   # the server log has the details


# ── Queries ───────────────────────────────────────────────────

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)]


class QueryRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    customer_id: Identifier | None = None
    conversation_id: Identifier | None = None

    def arguments(self) -> tuple[str, str | None, str | None]:
        return self.query, self.customer_id or None, self.conversation_id or None


def _check_limits(request: Request) -> None:
    if not per_client.allow(client_address(request)) or not per_day.allow():
        raise HTTPException(429, "Too many requests. Please wait and try again.")


@app.get("/api/health")
def health():
    return {"status": "ok", "stack": "FastAPI+LangGraph+Groq+PostgreSQL+OpenTelemetry"}

@app.get("/api/customers")
def customers():
    return [{"id": c["customer_id"], "name": c["name"], "company": c["company"],
             "plan": c["plan"], "status": c["account_status"]}
            for c in repo.list_customers()]

@app.get("/api/knowledge")
def knowledge():
    """The plan rules and feature docs that the agents read, for the Docs page."""
    return {"plans": repo.get_feature_matrix(), "features": repo.list_feature_docs()}

@app.post("/api/query")
def query(body: QueryRequest, request: Request):
    _check_limits(request)
    try:
        return {"success": True, **run_investigation(*body.arguments())}
    except Exception:
        logging.exception("Query failed")
        return JSONResponse({"success": False, "error": SERVER_ERROR}, 500)

@app.post("/api/query/stream")
async def query_stream(body: QueryRequest, request: Request):
    """Same as /api/query, as one JSON object per line: steps while it runs, then the result."""
    _check_limits(request)
    loop, messages = asyncio.get_running_loop(), asyncio.Queue()

    def send(message: dict | None) -> None:
        loop.call_soon_threadsafe(messages.put_nowait, message)

    def work() -> None:
        try:
            result = run_investigation(
                *body.arguments(), on_step=lambda agent: send({"type": "step", "agent": agent}))
            send({"type": "result", "data": {"success": True, **result}})
        except Exception:
            logging.exception("Query failed")
            send({"type": "error", "error": SERVER_ERROR})
        finally:
            send(None)

    async def lines():
        # The agents are blocking code, so they run in a thread and the server stays responsive
        running = asyncio.create_task(run_in_threadpool(work))
        while (message := await messages.get()) is not None:
            yield json.dumps(message, default=str) + "\n"
        await running

    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Admin: customer data, so a token is required ──────────────

admin = [Depends(require_admin)]

@app.get("/api/traces", dependencies=admin)
def traces():
    return repo.list_events()

@app.post("/api/traces/clear", dependencies=admin)
def clear():
    repo.clear_events()
    return {"cleared": True}

@app.get("/api/session/{session_id}", dependencies=admin)
def session(session_id: str):
    return repo.list_events(session_id)

@app.get("/api/tickets", dependencies=admin)
def tickets():
    return repo.list_escalations()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 5001)), log_level="warning")
