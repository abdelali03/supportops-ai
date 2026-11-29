import asyncio
import os
from uuid import uuid4

import pytest
from langgraph.types import Command

from app.api.workflow import graph_config, initial_state
from app.config import Settings
from app.runtime import PostgresRuntime
from app.schemas.workflow import AgentTask, SupervisorPlan


@pytest.mark.integration
@pytest.mark.parametrize("approved,status", [(True, "approved"), (False, "rejected")])
def test_restart_checkpoint_and_approval(monkeypatch, approved, status):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated PostgreSQL database")
    if "test" not in url.rsplit("/", 1)[-1].split("?")[0].lower():
        pytest.fail("TEST_DATABASE_URL must name a dedicated test database")

    async def plan(_):
        return SupervisorPlan(tasks=[AgentTask(agent="email", instruction="Draft a report")])

    async def email(**_):
        return {"subject": "Test report", "body": "A durable test email draft.", "to": None}

    monkeypatch.setattr("app.graph.workflow.plan_request", plan)
    monkeypatch.setattr("app.graph.workflow.draft_email", email)

    async def scenario():
        settings = Settings(database_url=url)
        first = await PostgresRuntime(settings).open()
        thread = str(uuid4())
        try:
            await first.create_run(thread, "alice")
            config = graph_config(first, thread)
            await first.graph.ainvoke(initial_state("Draft a report"), config, durability="sync")
            snapshot = await first.graph.aget_state(config)
            assert snapshot.values["status"] == "pending_approval"
            await first.update_run(thread, "pending_approval")
        finally:
            await first.close()

        second = await PostgresRuntime(settings).open()
        try:
            assert (await second.owned_run(thread, "alice"))["status"] == "pending_approval"
            snapshot = await second.graph.aget_state(config)
            assert snapshot.values["email_draft"]["subject"] == "Test report"
            async with second.lock(thread):
                await second.reserve_decision(thread, approved)
                await second.graph.ainvoke(Command(resume={"approved": approved}), config, durability="sync")
            final = await second.graph.aget_state(config)
            assert final.values["status"] == status
            assert not final.next
            assert (await second.owned_run(thread, "alice"))["decision"] is approved
        finally:
            await second.close()

    asyncio.run(scenario())
