import asyncio
import json

from fastapi.testclient import TestClient

from app.main import app
from app.observability import TraceContext, context, emit
from app.schemas.workflow import AgentTask, SupervisorPlan
from tests.support import MemoryRuntime


def test_trace_metadata_redaction():
    runtime = MemoryRuntime()

    async def scenario():
        token = context.set(TraceContext(runtime, "thread"))
        try:
            await emit("test", error_type="ValueError", prompt="secret prompt", api_key="secret", customer="private")
        finally:
            context.reset(token)

    asyncio.run(scenario())
    encoded = json.dumps(runtime.trace_events)
    assert "secret" not in encoded and "private" not in encoded
    assert runtime.trace_events[0]["metadata"] == {"error_type": "ValueError"}


def test_trace_api_records_real_node_order(monkeypatch):
    async def plan(_):
        return SupervisorPlan(tasks=[AgentTask(agent="email", instruction="Draft a test email")])

    async def draft(**_):
        return {"subject": "Test email", "body": "A sufficiently long test email.", "to": None}

    monkeypatch.setattr("app.graph.workflow.plan_request", plan)
    monkeypatch.setattr("app.graph.workflow.draft_email", draft)
    client = TestClient(app)
    run = client.post("/workflow/run", json={"message": "Draft a test email"}).json()
    first = client.get(f"/workflow/{run['thread_id']}/trace").json()["events"]
    assert [e["event_type"] for e in first] == [
        "workflow_started", "agent_started", "agent_completed", "routing_decision",
        "agent_started", "agent_completed", "workflow_interrupted",
    ]
    assert first[3]["metadata"]["next_agent"] == "email"
    assert first[5]["duration_ms"] >= 0
    assert client.post("/workflow/approve", json={"thread_id": run["thread_id"], "approved": True}).status_code == 200
    events = client.get(f"/workflow/{run['thread_id']}/trace").json()["events"]
    assert "approval_received" in [e["event_type"] for e in events]
    assert events[-1]["event_type"] == "workflow_completed"
