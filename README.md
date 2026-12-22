# AgentDesk
### Multi-Agent Customer Support Intelligence System

**Author**: Harsh Tailor  
**Role**: AI Engineer  

---

## System Intuition & Project Goal

In enterprise SaaS ecosystems, customer support tickets are rarely solved by single-step database lookups. Instead, they require multi-hop reasoning across disjointed software silos: billing subscriptions, contract agreements (SLAs), feature flags, API documentation, and escalation protocols. 

A single monolithic LLM agent with access to dozens of tools often suffers from:
1. **Context Window Exhaustion**: Getting bogged down by excessive API responses and system logs.
2. **Tool-Use Hallucinations**: Making incorrect or unauthorized tool executions.
3. **Contradiction Blunders**: Failing to reconcile differences between documentation (which might say a feature is "available to all") and real-time database configurations.

**AgentDesk** solves this by implementing a **hub-and-spoke multi-agent system** orchestrated by a centralized state machine. A central **Orchestrator** agent dynamically plans the investigation and routes queries to dedicated specialist agents. These specialists handle domain-specific reasoning (Account, Feature, Contract, Escalation) and write findings back to a unified memory state, which the Orchestrator synthesizes into a final resolution.

---

## Architecture & Flow

AgentDesk utilizes a state-driven dynamic routing loop. Every specialist agent performs its action, updates the global state, and returns control to the Orchestrator for the next routing decision.

```mermaid
flowchart TD
    Start([Customer Query]) --> Orch
    
    subgraph Graph [AgentDesk StateGraph Loop]
        Orch["Orchestrator Agent<br>(Dynamic Planning & Routing)"]
        Account["Account Specialist"]
        Feature["Feature Specialist"]
        Contract["Contract Specialist"]
        Escalation["Escalation Specialist"]
        Synthesis["Synthesis Node"]
        
        Orch -->|Route Decision| Account
        Orch -->|Route Decision| Feature
        Orch -->|Route Decision| Contract
        Orch -->|Route Decision| Escalation
        
        Account -->|Update State| Orch
        Feature -->|Update State| Orch
        Contract -->|Update State| Orch
        Escalation -->|Investigation Complete| Synthesis
    end
    
    Synthesis --> End([Resolved Support UI / Response])
```

### Specialist Sub-Agents
* **Account Specialist**: Queries user subscription status, billing health, seat counts, and lifecycle stages.
* **Feature Specialist**: Reconciles user query features against configuration databases and documentation files.
* **Contract Specialist**: Validates SLA priority response windows and account contract terms.
* **Escalation Specialist**: Automates the handoff and generates structured support tickets if issues cannot be resolved programmatically.

---

##  Key AI Engineering Pillars

### 1. State-Machine Orchestration (LangGraph)
The system is built on **LangGraph**, representing the multi-agent flow as a directed cyclic graph. Instead of hardcoded routing logic, the graph's nodes share a centralized `SupportState` memory object. This enforces clean separation of concerns: specialists do not need to know about each other; they only read from and write to the shared context.

### 2. Cognitive Planning & Re-Routing
Rather than executing a static sequence of actions, the **Orchestrator** acts as a dynamic planner. Based on the initial query, it generates an investigation plan. After each specialist agent executes and saves its findings (e.g. finding that the customer's account is suspended), the Orchestrator re-evaluates the state and can dynamically alter the plan—avoiding unnecessary tool calls and saving latency and token costs.

### 3. Structural Conflict Detection & Resolution
A common issue in customer support is mismatched information (e.g., public documentation claims a feature is free, but the backend DB requires a Pro plan). AgentDesk contains dedicated logic within the Feature Agent to compare DB state with documentation state. If a conflict is discovered, it is explicitly flagged in the global context. The system is designed with a strict prioritization rule: **production database state always overrides generic documentation**.

### 4. Failure Handling
* **LLM failures**: each step has a fallback, so one failed or invalid reply does not end the request.
* **Business rules**: a suspended account, a confirmed SLA breach or an unknown customer ID always goes to a person. The LLM cannot overrule this.
* **Guardrail**: if the security check cannot run, the query is stopped.

### 5. Production Observability & Telemetry
Every run is traced with **OpenTelemetry** as `investigation > invoke_agent > chat / execute_tool`. Each trace records:
* The model that answered, including failed attempts before a fallback.
* Input and output tokens, and latency.
* Routing decisions, findings, conflicts and tickets.
* Errors, marked on the exact step that failed.

Traces go over OTLP to the backend set in `OTEL_EXPORTER_OTLP_ENDPOINT`. To view them locally with Phoenix:

```bash
docker compose up -d      # then open http://localhost:6006
```

Copy the two `OTEL_` lines from `.env.example` into `.env` to turn export on. Full prompts and tool data are exported only when `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true`.

This ensures the agent workflows can be audited, debugged, and optimized continuously.

---

## Tech Stack
* **LLM Backbone**: GPT-OSS 120B (via Groq)
* **Agent Framework**: LangGraph
* **Web Services**: FastAPI (Backend API), React (Interactive Frontend)
* **Database**: PostgreSQL
* **Observability**: OpenTelemetry (OTLP), viewed in Arize Phoenix
* **Testing**: Python `unittest` framework

---

## Running Locally

You need Docker and a [Groq API key](https://console.groq.com/keys).

```bash
cp .env.example .env              # then add your GROQ_API_KEY
docker compose up -d --build
```

* App: http://localhost:8080
* API docs: http://localhost:8080/docs
* Traces: http://localhost:6006

The first start creates the tables and loads 25 sample customers. `docker compose down` stops everything and keeps the data.

### For coding, without rebuilding images

```bash
docker compose up -d postgres phoenix
pip install -r requirements.txt
python app.py                     # API on http://localhost:5001
cd frontend && npm install && npm run dev
```

---

## Testing & Evaluation Suite

**Offline tests** use a separate PostgreSQL database and make no LLM calls. They run in CI on every push:
```bash
python -m unittest discover -s tests -t .
```

**Live evals** run the 12 scenarios in [query_results.json](results/query_results.json) against the real LLM:
```bash
python -m evals.runner
```
A scenario passes only if every rule holds: escalation decision, required agents, conflict detection, key facts, ticket ID, no placeholders, and a quality score of at least 4 out of 5 from an LLM judge. Scores are added to the traces, and the report is saved to `results/eval_report.json`.

---
