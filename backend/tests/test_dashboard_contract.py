import asyncio

from app.graph.workflow import analytics_node
from app.schemas.workflow import ChartData, WorkflowResponse


def test_chart_data_validation():
    chart = ChartData(
        title="Rückgaben",
        days=30,
        total=4,
        points=[
            {"label": "Damaged", "value": 2},
            {"label": "Defective", "value": 1},
            {"label": "Wrong size", "value": 1},
        ],
    )

    response = WorkflowResponse(
        thread_id="test-thread",
        status="completed",
        reply="Vier Rückgaben",
        chart=chart,
    )

    payload = response.model_dump()

    assert payload["chart"]["total"] == 4
    assert len(payload["chart"]["points"]) == 3


def test_analytics_node_creates_chart(monkeypatch):
    async def fake_analytics(question):
        assert "30 Tage" in question

        return {
            "reply": "Vier Rückgaben",
            "mode": "analytics_agent",
            "tools_used": ["get_return_statistics"],
            "analytics_data": {
                "days": 30,
                "total_returns": 4,
                "breakdown": [
                    {"reason": "Damaged", "count": 2},
                    {"reason": "Defective", "count": 1},
                    {"reason": "Wrong size", "count": 1},
                ],
            },
        }

    monkeypatch.setattr(
        "app.graph.workflow.ask_analytics_agent",
        fake_analytics,
    )

    state = {
        "user_request": "Rückgaben analysieren",
        "tasks": [{
            "agent": "analytics",
            "instruction": "Rückgaben der letzten 30 Tage",
        }],
        "task_index": 0,
        "results": [],
        "agents_used": [],
        "tools_used": [],
        "sources": [],
    }

    updates = asyncio.run(analytics_node(state))

    assert updates["chart"]["total"] == 4
    assert updates["chart"]["days"] == 30
    assert updates["chart"]["points"][0] == {
        "label": "Damaged",
        "value": 2,
    }
    assert updates["agents_used"] == ["analytics"]
