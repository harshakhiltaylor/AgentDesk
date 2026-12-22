"""
app.py — AgentDesk Flask Backend
"""
import json, logging, os, queue, sys, threading
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

log = logging.getLogger("werkzeug"); log.setLevel(logging.ERROR)
logging.basicConfig(level=logging.INFO,
    format="  %(asctime)s.%(msecs)03d  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S", stream=sys.stdout)

from flask import Flask, Response, jsonify, request
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix

from agents.graph import run_investigation
from agents.llm_client import MODELS
from database import db, repository as repo
from monitoring.telemetry import configure_exporters
from security import RateLimiter, admin_only

MAX_QUERY_LENGTH = 2000
SERVER_ERROR = "Something went wrong on our side. Please try again."
LOCAL_SITES = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"

TRACE_ENDPOINT = configure_exporters()
db.setup()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
CORS(app, origins=[o.strip() for o in (os.getenv("ALLOWED_ORIGINS") or LOCAL_SITES).split(",") if o.strip()])
if os.getenv("BEHIND_PROXY") == "true":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)   # the visitor's address, not the proxy's

per_client = RateLimiter(int(os.getenv("RATE_LIMIT_PER_MINUTE") or 10), 60)
per_day    = RateLimiter(int(os.getenv("RATE_LIMIT_PER_DAY") or 500), 86_400)


def _banner():
    c="\033[36m"; b="\033[1m"; r="\033[0m"
    print(flush=True)
    print(f"  {c}{'━'*60}{r}", flush=True)
    print(f"  {c}{b}  🤖  AgentDesk (Agent Days) — LangGraph + Groq + OpenTelemetry{r}", flush=True)
    print(f"  {c}  Stack    : LangGraph · {MODELS[0]} · PostgreSQL · OpenTelemetry{r}", flush=True)
    print(f"  {c}  API      : http://localhost:5001{r}", flush=True)
    print(f"  {c}  Traces   : {TRACE_ENDPOINT or 'off (OTEL_EXPORTER_OTLP_ENDPOINT not set)'}{r}", flush=True)
    print(f"  {c}{'━'*60}{r}", flush=True)
    print(flush=True)


def _read_query():
    """Validate the request. Returns (arguments, None) or (None, error response)."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return None, (jsonify({"error": "A JSON object is required"}), 400)
    fields = {name: body.get(name) or "" for name in ("query", "customer_id", "conversation_id")}
    if not all(isinstance(v, str) for v in fields.values()):
        return None, (jsonify({"error": "All fields must be text"}), 400)
    fields = {name: value.strip() for name, value in fields.items()}
    if not fields["query"]:
        return None, (jsonify({"error": "query is required"}), 400)
    if len(fields["query"]) > MAX_QUERY_LENGTH:
        return None, (jsonify({"error": f"query is longer than {MAX_QUERY_LENGTH} characters"}), 400)
    if len(fields["customer_id"]) > 64 or len(fields["conversation_id"]) > 64:
        return None, (jsonify({"error": "ID is too long"}), 400)
    if not per_client.allow(request.remote_addr or "unknown") or not per_day.allow():
        return None, (jsonify({"error": "Too many requests. Please wait and try again."}), 429)
    return (fields["query"], fields["customer_id"] or None, fields["conversation_id"] or None), None


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "stack": "LangGraph+Groq+PostgreSQL+OpenTelemetry"})

@app.route("/api/customers")
def customers():
    return jsonify([
        {"id": c["customer_id"], "name": c["name"], "company": c["company"],
         "plan": c["plan"], "status": c["account_status"]}
        for c in repo.list_customers()
    ])

@app.route("/api/query", methods=["POST"])
def query():
    args, error = _read_query()
    if error:
        return error
    try:
        return jsonify({"success": True, **run_investigation(*args)})
    except Exception:
        logging.exception("Query failed")
        return jsonify({"success": False, "error": SERVER_ERROR}), 500

@app.route("/api/query/stream", methods=["POST"])
def query_stream():
    """Same as /api/query, as one JSON object per line: steps while it runs, then the result."""
    args, error = _read_query()
    if error:
        return error
    messages = queue.Queue()

    def work():
        try:
            result = run_investigation(
                *args, on_step=lambda agent: messages.put({"type": "step", "agent": agent}))
            messages.put({"type": "result", "data": {"success": True, **result}})
        except Exception:
            logging.exception("Query failed")
            messages.put({"type": "error", "error": SERVER_ERROR})
        finally:
            messages.put(None)

    def lines():
        while (message := messages.get()) is not None:
            yield json.dumps(message, default=str) + "\n"

    threading.Thread(target=work, daemon=True).start()
    return Response(lines(), mimetype="application/x-ndjson",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

# ── Admin: customer data, so a token is required ──────────────

@app.route("/api/traces")
@admin_only
def traces():
    return jsonify(repo.list_events())

@app.route("/api/traces/clear", methods=["POST"])
@admin_only
def clear():
    repo.clear_events(); return jsonify({"cleared": True})

@app.route("/api/session/<sid>")
@admin_only
def session(sid):
    return jsonify(repo.list_events(sid))

@app.route("/api/tickets")
@admin_only
def tickets():
    return jsonify(repo.list_escalations())

if __name__ == "__main__":
    _banner()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5001)), debug=False, use_reloader=False, threaded=True)
