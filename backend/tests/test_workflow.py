import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.graph.workflow import get_workflow
from app.schemas.workflow import AgentTask, SupervisorPlan


client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_graph():
    get_workflow.cache_clear()
    yield
    get_workflow.cache_clear()


def test_multi_agent_routing(monkeypatch):
    async def fake_plan(request):
        return SupervisorPlan(tasks=[
            AgentTask(
                agent="analytics",
                instruction="Rückgaben analysieren",
            ),
            AgentTask(
                agent="knowledge",
                instruction="Richtlinien prüfen",
            ),
        ])

    async def fake_analytics(question):
        return {
            "reply": "Es gab vier Rückgaben.",
            "mode": "analytics_agent",
            "tools_used": ["get_return_statistics"],
        }

    async def fake_knowledge(question):
        return {
            "reply": "Die Rückgabefrist beträgt 30 Tage.",
            "mode": "knowledge_agent",
            "tools_used": ["search_company_policies"],
            "sources": ["knowledge_base/returns.md"],
        }

    monkeypatch.setattr(
        "app.graph.workflow.plan_request",
        fake_plan,
    )
    monkeypatch.setattr(
        "app.graph.workflow.ask_analytics_agent",
        fake_analytics,
    )
    monkeypatch.setattr(
        "app.graph.workflow.ask_knowledge_agent",
        fake_knowledge,
    )

    response = client.post(
        "/workflow/run",
        json={
            "message": "Analysiere Rückgaben und prüfe die Richtlinien"
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "completed"
    assert data["agents_used"] == ["analytics", "knowledge"]
    assert "get_return_statistics" in data["tools_used"]
    assert "search_company_policies" in data["tools_used"]
    assert "knowledge_base/returns.md" in data["sources"]


@pytest.mark.parametrize(
    "approved,expected_status",
    [
        (True, "approved"),
        (False, "rejected"),
    ],
)
def test_email_human_approval(
    monkeypatch,
    approved,
    expected_status,
):
    async def fake_plan(request):
        return SupervisorPlan(tasks=[
            AgentTask(
                agent="email",
                instruction="Erstelle einen E-Mail-Bericht",
            ),
        ])

    async def fake_email(user_request, results):
        return {
            "subject": "Rückgabebericht",
            "body": "Das ist unser automatisch erzeugter Testbericht.",
            "to": None,
        }

    monkeypatch.setattr(
        "app.graph.workflow.plan_request",
        fake_plan,
    )
    monkeypatch.setattr(
        "app.graph.workflow.draft_email",
        fake_email,
    )

    first = client.post(
        "/workflow/run",
        json={"message": "Erstelle einen E-Mail-Bericht"},
    )

    assert first.status_code == 200

    data = first.json()

    assert data["status"] == "pending_approval"
    assert data["email_draft"]["subject"] == "Rückgabebericht"

    thread_id = data["thread_id"]

    second = client.post(
        "/workflow/approve",
        json={
            "thread_id": thread_id,
            "approved": approved,
        },
    )

    assert second.status_code == 200
    assert second.json()["status"] == expected_status

    third = client.post(
        "/workflow/approve",
        json={
            "thread_id": thread_id,
            "approved": approved,
        },
    )

    assert third.status_code == 409


def test_workflow_rejects_empty_message():
    response = client.post(
        "/workflow/run",
        json={"message": ""},
    )

    assert response.status_code == 422
