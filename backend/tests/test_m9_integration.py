import asyncio
import os
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_postgres import PGVector
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Base, Customer, Order, ReturnRequest
from app.db.session import make_readonly
from app.main import create_app
from app.runtime import PostgresRuntime
from app.schemas.workflow import AgentTask, SupervisorPlan
from app.services.analytics_service import get_return_summary
from tests.test_security import ALICE, BOB, email_providers

pytestmark = pytest.mark.integration


@pytest.fixture
def test_url():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated database")
    if "test" not in url.rsplit("/", 1)[-1].split("?")[0].lower():
        pytest.fail("Refusing to use a non-test database")
    return url


@pytest.mark.parametrize("approved,status", [(True, "approved"), (False, "rejected")])
def test_api_restart_ownership_trace_and_concurrent_approval(monkeypatch, test_url, approved, status):
    email_providers(monkeypatch)

    async def scenario():
        settings = Settings(database_url=test_url, api_tokens={"alice": ALICE, "bob": BOB})
        first = await PostgresRuntime(settings).open()
        auth = {"Authorization": f"Bearer {ALICE}", "X-Request-ID": "integration-first"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(settings, first)), base_url="http://test", headers=auth) as client:
            assert (await client.get("/ready")).status_code == 200
            result = await client.post("/workflow/run", json={"message": "Draft a report"})
            assert result.status_code == 200, result.text
            thread = result.json()["thread_id"]
            assert result.json()["status"] == "pending_approval"
            trace = (await client.get(f"/workflow/{thread}/trace")).json()["events"]
            assert trace[0]["request_id"] == "integration-first"
        await first.close()

        second, other = await PostgresRuntime(settings).open(), await PostgresRuntime(settings).open()
        try:
            app = create_app(settings, second)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", headers=auth) as client:
                assert (await client.get(f"/workflow/{thread}")).json()["email_draft"]["subject"] == "Report"
                assert (await client.get(f"/workflow/{thread}/trace")).json()["events"] == trace
                bob = {"Authorization": f"Bearer {BOB}"}
                assert (await client.get(f"/workflow/{thread}", headers=bob)).status_code == 404
                assert (await client.get(f"/workflow/{thread}/trace", headers=bob)).status_code == 404
                assert (await client.post("/workflow/approve", headers=bob, json={"thread_id": thread, "approved": approved})).status_code == 404
                async with second.lock(thread):
                    with pytest.raises(HTTPException) as locked:
                        async with other.lock(thread):
                            pytest.fail("Cross-connection lock did not exclude resume")
                    assert locked.value.status_code == 409
                results = await asyncio.gather(*[
                    client.post("/workflow/approve", json={"thread_id": thread, "approved": approved}) for _ in range(2)
                ])
                assert sorted(result.status_code for result in results) == [200, 409]
                assert (await client.get(f"/workflow/{thread}")).json()["status"] == status
                events = (await client.get(f"/workflow/{thread}/trace")).json()["events"]
                assert sum(event["event_type"] == "approval_received" for event in events) == 1
                assert events[-1]["status"] == status
        finally:
            await second.close()
            await other.close()

    asyncio.run(scenario())


def test_reserved_decision_survives_crash_before_resume(monkeypatch, test_url):
    email_providers(monkeypatch)

    async def scenario():
        settings = Settings(database_url=test_url, api_tokens={"alice": ALICE})
        auth = {"Authorization": f"Bearer {ALICE}"}
        first = await PostgresRuntime(settings).open()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(settings, first)), base_url="http://test", headers=auth) as client:
            thread = (await client.post("/workflow/run", json={"message": "Draft report"})).json()["thread_id"]
        await first.reserve_decision(thread, True)
        await first.close()
        second = await PostgresRuntime(settings).open()
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(settings, second)), base_url="http://test", headers=auth) as client:
                assert (await client.post("/workflow/approve", json={"thread_id": thread, "approved": False})).status_code == 409
                result = await client.post("/workflow/approve", json={"thread_id": thread, "approved": True})
                assert result.status_code == 200 and result.json()["status"] == "approved"
        finally:
            await second.close()

    asyncio.run(scenario())


def test_real_postgres_sql_and_readonly_transaction(test_url):
    url = test_url.replace("postgresql://", "postgresql+psycopg://")
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        before = get_return_summary(db, 30)["total_returns"]
        customer = Customer(name="Integration", email=f"{uuid4()}@example.test")
        db.add(customer)
        db.flush()
        order = Order(customer_id=customer.id, total_amount=10, status="delivered")
        db.add(order)
        db.flush()
        db.add(ReturnRequest(order_id=order.id, reason="Integration", status="pending"))
        db.commit()
        assert get_return_summary(db, 30)["total_returns"] == before + 1
        db.rollback()
        make_readonly(db)
        with pytest.raises(Exception, match="read-only"):
            db.execute(text("UPDATE customers SET name='Must not change'"))
        db.rollback()
    engine.dispose()


class FixedEmbeddings(Embeddings):
    def embed_documents(self, texts):
        return [[1.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text):
        return [1.0, 0.0, 0.0]


def test_pgvector_retrieval_with_deterministic_embeddings(test_url):
    engine = create_engine(test_url.replace("postgresql://", "postgresql+psycopg://"))
    store = PGVector(embeddings=FixedEmbeddings(), collection_name=f"m9_test_{uuid4().hex}", connection=engine, embedding_length=3, use_jsonb=True)
    store.add_documents([Document(page_content="Return within 30 days", metadata={"source": "knowledge_base/returns.md"})], ids=[str(uuid4())])
    matches = store.similarity_search("return policy", k=3)
    assert len(matches) == 1
    assert matches[0].metadata["source"] == "knowledge_base/returns.md"
    engine.dispose()
