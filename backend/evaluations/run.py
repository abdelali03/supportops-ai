"""python -m evaluations.run --mode fixture --output evaluations/results.json"""
import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timezone
from statistics import mean
from pathlib import Path
from time import perf_counter

import httpx

from app.api.workflow import initial_state
from app.observability import TraceContext, context
from app.schemas.workflow import WorkflowResponse
from app.tools.analytics_tools import get_return_statistics
from app.tools.knowledge_tools import search_company_policies
from evaluations.fixtures import providers
from tests.support import MemoryRuntime


def score(case, response, events):
    checks = {
        "agent_selection": response["agents_used"] == case["agents"],
        "tool_selection": set(response["tools_used"]) == set(case["tools"]),
        "source_attribution": set(response["sources"]) == set(case["sources"]),
        "workflow_status": response["status"] == case["status"],
        "approval_enforcement": (response["status"] == "pending_approval") == case["approval"],
        "structured_output": True,  # validated by WorkflowResponse before scoring
    }
    metrics = {"unnecessary_agents": len(set(response["agents_used"]) - set(case["agents"]))}
    if "chart_total" in case:
        chart = response.get("chart") or {}
        checks["sql_correctness"] = chart.get("total") == case["chart_total"] and chart.get("days") == case["chart_days"]
        checks["chart_consistency"] = chart.get("total") == sum(p["value"] for p in chart.get("points", []))
    if case["approval"]:
        draft = response.get("email_draft") or {}
        checks["email_fields"] = bool(draft.get("subject") and draft.get("body")) and draft.get("to") is None
        if response.get("chart"):
            chart = response["chart"]
            supported = {str(chart["total"]), str(chart["days"])} | {str(point["value"]) for point in chart["points"]}
            checks["email_numeric_consistency"] = set(re.findall(r"\b\d+\b", draft.get("body", ""))) <= supported
    if "answer_contains" in case:
        checks["reference_answer_match"] = case["answer_contains"] in response["reply"]
    if "relevant_sources" in case:
        relevant, retrieved = set(case["relevant_sources"]), response["sources"][:3]
        hits = len(relevant & set(retrieved))
        metrics.update(recall_at_3=hits / len(relevant), precision_at_3=hits / len(retrieved) if retrieved else 0)
    usage = [event["metadata"] for event in events if "input_tokens" in event["metadata"]]
    metrics["tokens"] = sum(item.get("input_tokens", 0) + item.get("output_tokens", 0) for item in usage) if usage else None
    return checks, metrics


async def run(mode, url, token):
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    results = []
    async with httpx.AsyncClient(base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=240) as client:
        for case in cases:
            start = perf_counter()
            try:
                if case.get("kind") == "tool":
                    if mode == "live":
                        results.append({"id": case["id"], "skipped": "Tool validation cases run only in fixture mode"})
                        continue
                    selected = search_company_policies if case.get("tool") == "knowledge" else get_return_statistics
                    try:
                        await selected.ainvoke(case["tool_input"])
                        checks = {"input_rejected": False}
                    except (ValueError, TypeError):
                        checks = {"input_rejected": True}
                    metrics = {}
                else:
                    if mode == "fixture":
                        runtime = MemoryRuntime()
                        trace_token = context.set(TraceContext(runtime, case["id"]))
                        try:
                            response = await runtime.graph.ainvoke(initial_state(case["message"]), {"configurable": {"thread_id": case["id"]}, "recursion_limit": 24})
                        finally:
                            context.reset(trace_token)
                        payload = WorkflowResponse(thread_id=case["id"], **{key: response[key] for key in ("status", "reply", "agents_used", "tools_used", "sources", "email_draft")}, chart=response.get("chart")).model_dump()
                        events = runtime.trace_events
                    else:
                        response = await client.post("/workflow/run", json={"message": case["message"]})
                        response.raise_for_status()
                        payload = WorkflowResponse.model_validate(response.json()).model_dump()
                        trace = await client.get(f"/workflow/{payload['thread_id']}/trace")
                        trace.raise_for_status()
                        events = trace.json()["events"]
                    checks, metrics = score(case, payload, events)
                results.append({"id": case["id"], "passed": all(checks.values()), "checks": checks, "metrics": metrics,
                                "latency_ms": round((perf_counter() - start) * 1000, 2)})
            except Exception as exc:
                results.append({"id": case["id"], "passed": False, "error_type": type(exc).__name__, "latency_ms": round((perf_counter() - start) * 1000, 2)})
    dimensions = {}
    for key in {key for result in results for key in result.get("checks", {})}:
        values = [result["checks"][key] for result in results if key in result.get("checks", {})]
        dimensions[key] = {"passed": sum(values), "evaluated": len(values), "rate": sum(values) / len(values)}
    executed = [result for result in results if "passed" in result]
    return {"dataset_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
            "mode": mode, "provider": "mocked" if mode == "fixture" else "live", "results": results, "dimensions": dimensions,
            "execution_error_rate": sum("error_type" in result for result in executed) / len(executed) if executed else None,
            "mean_latency_ms": mean(result["latency_ms"] for result in executed) if executed else None,
            "passed": sum(r.get("passed", False) for r in results), "executed": sum("passed" in r for r in results),
            "limitations": ["Fixture scores measure regression behavior with mocked providers, not Gemini quality.",
                             "Recall/precision use labeled source files, not chunk-level relevance.",
                             "Reference answer matching is not a semantic groundedness judge.",
                             "No cost estimates or LLM judge scores are generated."]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["fixture", "live"], default="fixture")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("evaluations/results.json"))
    args = parser.parse_args()
    if args.mode == "live" and not os.getenv("EVAL_API_TOKEN"):
        parser.error("Set EVAL_API_TOKEN for live evaluations (Gemini calls may incur costs)")
    if args.mode == "fixture":
        with providers():
            report = asyncio.run(run(args.mode, args.url, ""))
    else:
        report = asyncio.run(run(args.mode, args.url, os.environ["EVAL_API_TOKEN"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{report['mode']}: {report['passed']}/{report['executed']} passed; JSON: {args.output}")
    for result in report["results"]:
        print(f"  {result['id']}: {'SKIP' if 'skipped' in result else 'PASS' if result['passed'] else 'FAIL'}")
    return 0 if report["passed"] == report["executed"] else 1


if __name__ == "__main__":
    sys.exit(main())
