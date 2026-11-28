import json

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage

from app.main import app
from app.rag.ingest import prepare_documents
from app.rag.store import PROJECT_ROOT
from app.tools.knowledge_tools import search_company_policies

client = TestClient(app)


def test_document_preparation_is_deterministic():
    directory = PROJECT_ROOT / "knowledge_base"

    docs1, ids1 = prepare_documents(directory)
    docs2, ids2 = prepare_documents(directory)

    assert len(docs1) >= 3
    assert ids1 == ids2
    assert len(ids1) == len(set(ids1))

    for doc in docs1:
        assert doc.page_content
        assert doc.metadata["source"].startswith(
            "knowledge_base/"
        )


def test_knowledge_tool(monkeypatch):
    def fake_search(question: str, k: int):
        assert k == 3

        return [{
            "source": "knowledge_base/returns.md",
            "chunk_index": 0,
            "text": "Die Rückgabefrist beträgt 30 Tage.",
        }]

    monkeypatch.setattr(
        "app.tools.knowledge_tools.search_policy_chunks",
        fake_search,
    )

    result = search_company_policies.invoke({
        "question": "Wie lange ist die Rückgabefrist?"
    })

    payload = json.loads(result)

    assert payload["matches"][0]["source"] == (
        "knowledge_base/returns.md"
    )


def test_agent_extracts_sources(monkeypatch):
    from app.agents.knowledge_agent import ask_knowledge_agent

    class FakeAgent:
        async def ainvoke(self, data, config):
            return {
                "messages": [
                    ToolMessage(
                        name="search_company_policies",
                        tool_call_id="call-1",
                        content=json.dumps({
                            "matches": [{
                                "source": "knowledge_base/returns.md",
                                "text": "30 Tage",
                            }]
                        }),
                    ),
                    AIMessage(
                        content="Die Rückgabefrist beträgt 30 Tage."
                    ),
                ]
            }

    monkeypatch.setattr(
        "app.agents.knowledge_agent.get_knowledge_agent",
        lambda: FakeAgent(),
    )

    import asyncio

    result = asyncio.run(
        ask_knowledge_agent("Wie lange ist die Frist?")
    )

    assert result["tools_used"] == [
        "search_company_policies"
    ]
    assert result["sources"] == [
        "knowledge_base/returns.md"
    ]


def test_knowledge_api(monkeypatch):
    async def fake_agent(question: str):
        return {
            "reply": "Die Frist beträgt 30 Tage.",
            "mode": "knowledge_agent",
            "tools_used": ["search_company_policies"],
            "sources": ["knowledge_base/returns.md"],
        }

    monkeypatch.setattr(
        "app.api.knowledge.ask_knowledge_agent",
        fake_agent,
    )

    response = client.post(
        "/knowledge/ask",
        json={"question": "Wie lange ist die Rückgabefrist?"},
    )

    assert response.status_code == 200
    assert response.json()["mode"] == "knowledge_agent"
    assert response.json()["sources"] == [
        "knowledge_base/returns.md"
    ]


def test_knowledge_api_rejects_empty_question():
    response = client.post(
        "/knowledge/ask",
        json={"question": ""},
    )

    assert response.status_code == 422
