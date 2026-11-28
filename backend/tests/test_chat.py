from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

def test_chat_accepts_valid_message(monkeypatch):
    async def fake_agent(question: str) -> dict:
        assert question == "Wie viele Rückgaben gab es?"

        return {
            "reply": "Wir hatten vier Rückgaben.",
            "mode": "analytics_agent",
            "tools_used": ["get_return_statistics"],
        }

    monkeypatch.setattr(
        "app.main.ask_analytics_agent",
        fake_agent,
    )

    response = client.post(
        "/chat",
        json={"message": "Wie viele Rückgaben gab es?"},
    )

    assert response.status_code == 200
    assert response.json()["mode"] == "analytics_agent"
    assert response.json()["tools_used"] == [
        "get_return_statistics"
    ]

def test_chat_rejects_empty_message():
    response = client.post(
        "/chat",
        json={"message": ""},
    )

    assert response.status_code == 422
