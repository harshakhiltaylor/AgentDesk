"""
runner.py
---------
Runs the scenarios against the real LLM and scores them.

  python -m evals.runner                 all scenarios
  python -m evals.runner --ids 3,4       some of them
  python -m evals.runner --no-judge      rules only, fewer LLM calls

Writes results/eval_report.json. Exits with 1 if any scenario fails.
"""
import argparse
import contextlib
import io
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from opentelemetry.trace import StatusCode

from evals import checks
from monitoring.telemetry import otel_tracer

RESULTS = Path(__file__).parent.parent / "results"


def load_scenarios(ids: set[int] | None = None) -> list[dict]:
    scenarios = json.loads((RESULTS / "query_results.json").read_text())["scenarios"]
    return [s for s in scenarios if not ids or s["id"] in ids]


def run_scenario(scenario: dict, use_judge: bool = True) -> dict:
    """Run and score one scenario. The scores are added to its trace."""
    from agents.graph import run_investigation
    from evals import judge

    started = time.time()
    with otel_tracer.start_as_current_span("evaluation", attributes={
            "agentdesk.eval.scenario": scenario["id"]}) as span:
        row = {"id": scenario["id"], "query": scenario["query"], "score": None, "error": None}
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                result = run_investigation(scenario["query"], scenario["customer_id"])
                outcome = checks.run(scenario, result)
                if use_judge and not scenario.get("blocked"):
                    verdict = judge.grade(scenario, result)
                    row |= {"score": verdict.score, "judge_reason": verdict.reason}
                    outcome["quality"] = verdict.score >= judge.PASS_SCORE
            row |= {"session_id": result["session_id"], "plan": result["plan"],
                    "escalated": result["escalated"], "response": result["response"],
                    "failed_checks": [name for name, ok in outcome.items() if not ok]}
        except Exception as e:
            row |= {"error": re.sub(r"org_\w+", "org_***", str(e))[:300], "failed_checks": ["error"]}
        row["passed"] = not row["failed_checks"]
        row["seconds"] = round(time.time() - started, 1)

        span.set_attribute("agentdesk.eval.passed", row["passed"])
        span.set_attribute("agentdesk.eval.failed_checks", row["failed_checks"])
        if row["score"] is not None:
            span.set_attribute("agentdesk.eval.score", row["score"])
        if not row["passed"]:
            span.set_status(StatusCode.ERROR, ", ".join(row["failed_checks"]))
    return row


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", help="comma-separated scenario numbers")
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    from database import db
    from monitoring.telemetry import configure_exporters, provider
    db.setup()
    configure_exporters()

    scenarios = load_scenarios({int(i) for i in args.ids.split(",")} if args.ids else None)
    rows = []
    for scenario in scenarios:
        row = run_scenario(scenario, use_judge=not args.no_judge)
        rows.append(row)
        print(f"{'PASS' if row['passed'] else 'FAIL'}  #{row['id']:<3} {row['seconds']:>5}s  "
              f"score {row['score'] or '-'}  {row['query'][:52]:<52}  "
              f"{', '.join(row['failed_checks'])}", flush=True)

    passed = sum(r["passed"] for r in rows)
    print(f"\n{passed}/{len(rows)} passed")
    if not args.ids:
        (RESULTS / "eval_report.json").write_text(json.dumps(
            {"run_at": datetime.now().isoformat(timespec="seconds"), "passed": passed,
             "total": len(rows), "results": rows}, indent=2, ensure_ascii=False) + "\n")
    provider.force_flush()
    return 0 if rows and passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
