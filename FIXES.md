# AgentDesk fix log

Tracks the problems found in the code audit of 2026-12-22 and what was done about each.

## Done

### Section A: wrong behaviour (2026-12-22)

| # | Problem | Fix | Main files |
|---|---------|-----|------------|
| A1 | If the feature agent ran before the account agent, the plan was "unknown" and paying customers were told a feature was unavailable. | Plan, status and contract ID are loaded from the database before any agent runs. The database value always beats the LLM's copy. Anonymous users get availability listed per plan. | `agents/nodes.py`, `agents/graph.py` |
| A2 | The guardrail's block message was overwritten by a new LLM reply built from the malicious query. | A blocked query ends the run at once with a fixed message. No other LLM call sees it. | `agents/graph.py`, `agents/nodes.py` |
| A3 | If the guardrail call failed, the query was treated as safe. | It now fails closed. The user is asked to try again and no security ticket is created. A reply without a clear verdict counts as a failure. | `monitoring/guardrails.py`, `agents/nodes.py` |
| A4 | One failed LLM call crashed the whole request. | Router: keyword routing. Specialists: a summary built from tool data. Escalation: sent to a human. Final reply: a safe message with the ticket ID. Failures are listed in `failed_agents`, which the API now returns. | `agents/nodes.py`, `agents/graph.py` |
| A5 | Tickets could have a null priority and never stored the team. | Priority must be P1, P2 or P3, otherwise the routing table decides. The team is saved on the ticket. | `agents/nodes.py`, `tools/escalation_tools.py` |
| A6 | The SLA check had no reliable issue date. | The date comes from the customer's unanswered open ticket, then from wording such as "waiting 10 days", then from the router's guess. The router is now told today's date. | `agents/nodes.py`, `tools/contract_tools.py` |
| A7 | The LLM could decide not to escalate a suspended account or an SLA breach. | Both now always escalate as P1. A date guessed by the LLM cannot trigger this rule. | `agents/nodes.py`, `memory/graph_state.py` |
| A8 | Guardrail findings and decisions used different field names from the frontend. | They now use the same record format as every other agent. | `agents/nodes.py` |

### Found while fixing A

| Problem | Fix | File |
|---------|-----|------|
| None of the three configured Groq models is available any more, so every live query failed. | Replaced with `openai/gpt-oss-120b`, falling back to `openai/gpt-oss-20b`, with low reasoning effort. | `agents/llm_client.py` |

### How section A was checked

- 51 offline tests pass, 26 of them new in `tests/test_graph_behaviour.py`. They need no API key:
  `python3 -m unittest tests.test_graph_behaviour tests.test_tools tests.test_memory`
- Four live Groq queries gave the expected result: SLA breach, Enterprise SSO, prompt injection, suspended account.
- The full 12-scenario live suite (`tests/test_scenarios.py`) was not run.

### Known limits of section A

- The SLA rule only applies when the router chooses the contract agent.
- Waiting time is only recognised in digits ("10 days", not "ten days").
- If Groq is down, all queries are stopped at the guardrail.

### Section B: tracing (2026-12-22)

Langfuse is removed. Tracing is now OpenTelemetry only, viewed locally in Arize Phoenix.

| # | Problem | Fix | Main files |
|---|---------|-----|------------|
| B9 | Model and token data never reached the trace viewer. | Every LLM span carries the model, input tokens and output tokens. | `monitoring/tracer.py`, `agents/llm_client.py` |
| B10 | LLM and tool calls were not separate, typed steps. | Traces nest as `investigation > invoke_agent > chat / execute_tool`, using the OpenTelemetry GenAI names. | `monitoring/tracer.py`, `agents/graph.py` |
| B11 | Failed runs never closed their trace. | Spans always close. The failing step is marked as an error and `session.error` is logged. | `monitoring/tracer.py` |
| B12 | The wrong model name was logged and guardrail calls were missing. | The span is created where the API call happens, so it shows the real model, each failed attempt, and guardrail calls. | `agents/llm_client.py` |
| B13 | Two tracers and two Langfuse setups. | One OpenTelemetry setup. Both Langfuse files are deleted. | `monitoring/telemetry.py` |

**View traces:** `docker compose up -d`, then open http://localhost:6006 and choose the `agentdesk` project.

**Turn export off:** remove `OTEL_EXPORTER_OTLP_ENDPOINT` from `.env`. It is not set on Render, so nothing is exported there.

**Privacy:** queries, final replies, findings and decision reasons are always included in traces. Full prompts, LLM replies and tool data are left out unless `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true`.

**Phoenix login is off**, because its port is only open to this computer. Set `PHOENIX_ENABLE_AUTH` to `"true"` in `docker-compose.yml` before exposing it.

**Checked:** 65 offline tests pass, 14 of them new in `tests/test_tracing.py`. The frontend type check passes. One live query was read back from Phoenix with every agent, tool, model and token count present.

### Section A additions (2026-12-22)

| # | Problem | Fix | Main files |
|---|---------|-----|------------|
| A9 | The docs/database conflict was missed unless the router used one exact feature name. | Feature names are mapped to the catalogue. The conflict is only raised when the customer asks about limits or documentation. | `agents/nodes.py` |
| A10 | Replies could contain "[Customer Name]". | The real name is given to the writer, and leftovers are replaced before sending. | `agents/nodes.py` |
| A11 | A reply invented plans called "Standard or Premium". Found by the new evals. | The agent now sees which plans include the feature, and is told that no other plans exist. | `agents/nodes.py` |
| A12 | Ticket IDs were written with a look-alike hyphen, so copying one would not match, or were left out. Found by the new evals. | Characters are normalised, and the ID is added if missing. | `agents/nodes.py` |
| A13 | LLM replies with wrong types were passed on. | Every JSON reply is validated with Pydantic. An invalid reply uses the fallback. | `agents/schemas.py` |
| A14 | A rate-limited model was retried silently before the fallback was tried. | The next model is tried at once. If all are limited, it waits once, 20 seconds at most. | `agents/llm_client.py` |

An unknown customer ID now always goes to a person. A database outage is reported as an error, not as an unknown customer.

### Database (2026-12-22)

There was no database: data lived in Python dictionaries and memory. It is now PostgreSQL 17 in Docker.

- Tables: plans, feature_docs, customers, contracts, billing_history, support_tickets, escalation_tickets, conversation_turns, trace_events.
- `database/schema.sql` creates them, `database/repository.py` holds every query, and the first start loads the 25 sample customers from `data/`.
- Simulated delays and random tool failures were removed.
- `notify_support_team` is still simulated and now says so. No Slack or email is connected.

### Section C: evals (2026-12-22)

| # | Problem | Fix | Main files |
|---|---------|-----|------------|
| C14 | Evals passed when the plan or escalation was wrong. | Every rule must hold or the scenario fails. | `evals/checks.py`, `results/query_results.json` |
| C15 | Quality and conflicts were not scored. | Conflicts are checked by rule. An LLM judge scores quality, 4 of 5 needed. Scores are on the traces. | `evals/judge.py`, `evals/runner.py` |
| C16 | No CI. | Every push runs the offline tests and the frontend build. Live evals are started by hand. | `.github/workflows/` |

The escalation policy given to the LLM now also covers seat requests above the account's limit and wrong documentation, because the expected results require both.

### Section D: security and deployment (2026-12-22)

| # | Problem | Fix | Main files |
|---|---------|-----|------------|
| D17 | Open CORS, no limits, public traces. | Only listed sites may call the API. 10 queries a minute per visitor and 500 a day in total. Traces, tickets and sessions need `ADMIN_TOKEN`. Internal errors are not shown. | `security.py`, `app.py` |
| D18 | Traces and tickets were lost on restart; the event list grew forever. | Both are in PostgreSQL. The newest 20,000 events are kept. | `database/`, `monitoring/tracer.py` |
| D19 | 30-second timeout and broken API address on Render. | 180-second timeout with threads. The API address works with or without `https://`. Page refresh no longer gives 404. | `render.yaml`, `frontend/src/lib/api.ts` |
| D20 | Dependencies were not pinned. | All are pinned. Streamlit and other unused ones are removed. | `requirements.txt` |

### Section E (2026-12-22)

| # | Problem | Fix | Main files |
|---|---------|-----|------------|
| E21 | Old, unused agent code that could not be imported. | Deleted 13 files, plus `tests/test_memory.py`, which only tested them. | `agents/`, `memory/`, `monitoring/` |
| E22 | No conversation memory. | Follow-up questions see the last 3 turns. History never crosses customers, and blocked queries are not remembered. | `agents/graph.py`, `agents/nodes.py` |
| E23 | The API listed 5 of 25 customers. | It lists all of them. | `app.py` |
| E24 | The progress bar was a timer. | The page shows each agent as it starts, over `/api/query/stream`. | `app.py`, `frontend/src/` |
| E25 | Old model name in the UI and README. | Updated. | `frontend/`, `README.md` |

### How this round was checked

- After E21, 103 offline tests remain and pass on macOS. Before it, 113 passed on macOS (Python 3.14) and in a clean Linux container (Python 3.13) with the pinned packages.
- Gunicorn was started in that container with the Render settings and answered correctly.
- The UI was driven in a real browser with scripted LLM replies: live steps, ticket team, follow-up memory and Clear all work.
- Live evals on the final code are **incomplete**. Scenarios 1 to 5 passed with 5 out of 5. Then the Groq daily limit (100 requests per model) ran out, so 6 to 12 were not really tested.
- An earlier full run, before A11 and A12 were fixed, scored 8 of 12. The four failures (3, 6, 8, 10) were those two bugs. Scenario 3 has passed since; 6, 8 and 10 have offline tests but no live rerun yet.

### FastAPI (2026-12-22)

Flask and Gunicorn are removed. The API runs on FastAPI with Uvicorn.

- The addresses and replies are the same, so the frontend calls did not change.
- API documentation is generated at `/docs`.
- Requests are validated with Pydantic. Every error is `{"error": "..."}`.
- Agents run in threads, so the server keeps answering while queries run.
- The visitor's address for rate limits cannot be faked with `X-Forwarded-For`.
- Bodies over 64 KB are refused.
- Tables are created at server start, not when the file is imported.
- Files: `app.py`, `security.py`, `requirements.txt`, `render.yaml`, `tests/test_api.py`

Checked: 109 offline tests pass. In a real browser with scripted LLM replies, live steps, follow-ups and Clear work. Five parallel queries finished while `/api/health` still answered in 25 ms. The tests and the server also passed in a clean Linux container with Python 3.13.

### Docker (2026-12-22)

The whole app runs in Docker: `docker compose up -d --build`, then open http://localhost:8080.

| Container | What it does |
|---|---|
| `frontend` | Nginx: serves the React page and passes `/api` and `/docs` to the backend |
| `backend` | FastAPI on Python 3.13, not running as root, waits for the database |
| `postgres` | The data, kept in a volume |
| `phoenix` | Trace viewer |

- The page and the API share one address, so no CORS or API address setting is needed.
- All ports are only open to this computer. The backend has no port of its own.
- `.env` is never copied into an image.
- Render builds the backend from the same `Dockerfile`. The frontend stays a static site there, which needs no server.
- CI builds both images and checks that they answer.

Checked: all four containers start healthy. The page, API, docs and live progress work through Nginx in a real browser. Traces stay closed without a token. Data survives `docker compose down` and `up`. A live question ran out of Groq quota partway and was passed to a person, as designed, so a complete live answer has not been seen in Docker yet.

## New frontend

The site and the console were redesigned around one idea: each agent has its own colour and hand-drawn icon (`frontend/src/assets/agents`), used in the hero, the site and the live steps.

- The hero is in `frontend/src/components/ui/orbit-cards-hero.tsx`. Fonts and pictures are served by the site itself, so no font request goes to Google.
- The old contact form said "Message Sent Successfully!" and sent nothing. It now opens the visitor's mail app with the message filled in.
- The three example cases on the site use questions and reply excerpts from `results/eval_report.json`.
- The console shows the reply first. When an agent could not finish, it says why (for example "The daily Groq limit is used up") and what to do.
- Docs are at `/app/docs`, with search and ready-made questions. Feature docs and plan limits come from `GET /api/knowledge`, the same database rows the agents read.
- Works on phones. Motion can be paused, and stays off when the system asks for reduced motion.
- `portrait.webp`, `mountain.webp`, `moon.webp` and `sky.webp` came with the design from 21st.dev. Confirm their licence before commercial use.

## Invented app pages

Replies sent customers to pages that do not exist, such as "Settings → Developer → API Usage" or "Billing > Upgrade Plan". The reply writer was asked for next steps but was never told which pages exist.

- It now gets the setup steps from the feature docs, and may only name pages from them.
- `agents/app_pages.py` checks every reply. A bad one is rewritten once. If that does not help, the sentence is cut, or the whole list of steps is replaced by a request to reply.
- The check covers menu paths ("A → B"), named pages ("the Billing page"), named buttons ("click Upgrade Now") and places ("upper-right corner"). Unusual wording can still slip through.

## Still open

- [ ] Rerun the live evals when the Groq limit has reset: `python -m evals.runner --ids 6,7,8,9,10,11,12`
- [ ] Groq free tier: one question needs about 6 to 10 LLM calls, so 100 requests a day per model allows only about 20 questions a day over both models. Real use needs a paid Groq plan.
- [ ] No user login. Anyone who can open the site can query any customer. Needed before real customer data is used.
- [ ] No database backups and no migration tool. Startup creates missing tables but cannot change existing ones.
- [ ] Not deployed. `render.yaml` has not been tested on Render itself, and the CI workflows have not run on GitHub.

### Ideas, not started
- Human approval before a ticket is created
- Agents choosing their own tools
- Document search (`pgvector`), useful once there are many more documents
- MCP server for the tools
