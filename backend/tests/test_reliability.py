import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import app
from app.reliability import invoke_readonly
from app.schemas.workflow import SupervisorPlan
from app.tools.analytics_tools import get_return_statistics
from app.tools.knowledge_tools import search_company_policies


def test_transient_retry_is_bounded_and_uses_jitter():
    calls, delays = [], []

    async def operation():
        calls.append(1)
        raise ConnectionError("sensitive details")

    async def sleep(delay):
        delays.append(delay)

    with pytest.raises(ConnectionError):
        asyncio.run(invoke_readonly(operation, settings=Settings(retry_attempts=3), sleep=sleep, jitter=lambda low, high: high))
    assert len(calls) == 3
    assert delays == [0.5, 1.0]


def test_permanent_failure_is_not_retried():
    calls = []

    async def operation():
        calls.append(1)
        raise ValueError("bad structured output")

    with pytest.raises(ValueError):
        asyncio.run(invoke_readonly(operation))
    assert len(calls) == 1


def test_timeout_is_explicit():
    async def operation():
        await asyncio.sleep(1)

    with pytest.raises(TimeoutError):
        asyncio.run(invoke_readonly(operation, settings=Settings(llm_timeout_seconds=0.01, retry_attempts=1)))


@pytest.mark.parametrize("value", [0, 366, "30", True])
def test_statistics_tool_validates_before_database(value):
    with pytest.raises(ValidationError):
        get_return_statistics.invoke({"days": value})


def test_knowledge_tool_validates_before_retrieval():
    with pytest.raises(ValidationError):
        search_company_policies.invoke({"question": "  "})


def test_workflow_failure_never_reports_approval(monkeypatch):
    async def broken(_):
        raise ValueError("SECRET customer prompt")

    monkeypatch.setattr("app.graph.workflow.plan_request", broken)
    client = TestClient(app)
    response = client.post("/workflow/run", json={"message": "Create email report"})
    assert response.status_code == 502
    assert "SECRET" not in response.text
    thread = response.json()["detail"]["thread_id"]
    assert client.get(f"/workflow/{thread}").json()["status"] == "failed"
    assert client.post("/workflow/approve", json={"thread_id": thread, "approved": True}).status_code == 409
    assert client.get(f"/workflow/{thread}/trace").json()["events"][-1]["event_type"] == "workflow_failed"


def test_plan_has_enforced_task_bound():
    with pytest.raises(ValidationError):
        SupervisorPlan(tasks=[{"agent": "email", "instruction": "Draft report"}] * 4)


def test_embedding_sdk_deadline_and_attempt_limit():
    from app.rag.store import BoundedEmbeddings

    embeddings = BoundedEmbeddings.model_construct()
    config = embeddings._build_config()
    assert config.http_options.timeout == 20000
    assert config.http_options.retry_options.attempts == 1


def test_tool_deadline(monkeypatch):
    import time
    from app.observability import TraceContext, context
    from tests.support import MemoryRuntime

    def slow(question, k):
        time.sleep(0.05)
        return []

    monkeypatch.setattr("app.tools.knowledge_tools.search_policy_chunks", slow)

    async def scenario():
        runtime = MemoryRuntime(Settings(tool_timeout_seconds=0.001))
        token = context.set(TraceContext(runtime, "tool-timeout"))
        try:
            await search_company_policies.ainvoke({"question": "Return policy"})
        finally:
            context.reset(token)

    with pytest.raises(TimeoutError):
        asyncio.run(scenario())


def test_workflow_step_limit_blocks_approval(monkeypatch):
    from app.schemas.workflow import AgentTask
    from tests.test_security import ALICE, secured_client

    async def plan(_):
        return SupervisorPlan(tasks=[AgentTask(agent=agent, instruction="Execute bounded task") for agent in ("analytics", "knowledge", "email")])

    async def analytics(_):
        return {"reply": "Read database", "tools_used": []}

    async def knowledge(_):
        return {"reply": "Read policies", "tools_used": [], "sources": []}

    async def forbidden(**_):
        pytest.fail("Step limit allowed email execution")

    monkeypatch.setattr("app.graph.workflow.plan_request", plan)
    monkeypatch.setattr("app.graph.workflow.ask_analytics_agent", analytics)
    monkeypatch.setattr("app.graph.workflow.ask_knowledge_agent", knowledge)
    monkeypatch.setattr("app.graph.workflow.draft_email", forbidden)
    client = secured_client(recursion_limit=8)
    auth = {"Authorization": f"Bearer {ALICE}"}
    response = client.post("/workflow/run", headers=auth, json={"message": "Run combined task"})
    assert response.status_code == 502
    thread = response.json()["detail"]["thread_id"]
    state = client.get(f"/workflow/{thread}", headers=auth).json()
    assert state["status"] == "failed" and state["email_draft"] is None
    assert client.post("/workflow/approve", headers=auth, json={"thread_id": thread, "approved": True}).status_code == 409
