"""Explicit in-memory test double; never selected by application configuration."""
from contextlib import asynccontextmanager

from fastapi import HTTPException
from langgraph.checkpoint.memory import InMemorySaver

from app.config import Settings
from app.graph.workflow import get_workflow


class MemoryRuntime:
    def __init__(self, settings=None):
        self.settings = settings or Settings()
        self.graph = get_workflow(InMemorySaver())
        self.runs = {}
        self.locks = set()
        self.trace_events = []

    async def append_event(self, event):
        self.trace_events.append({**event.model_dump(mode="json"), "sequence": len(self.trace_events) + 1})

    async def events(self, thread_id, after=0, limit=1000):
        return [event for event in self.trace_events if event["thread_id"] == thread_id and event["sequence"] > after][:limit]

    async def close(self):
        pass

    async def ready(self):
        pass

    async def create_run(self, thread_id, owner_id):
        self.runs[thread_id] = {"thread_id": thread_id, "owner_id": owner_id, "status": "running", "decision": None}

    async def owned_run(self, thread_id, owner_id):
        row = self.runs.get(thread_id)
        if row is None or row["owner_id"] != owner_id:
            raise HTTPException(404, "Workflow not found")
        return dict(row)

    async def update_run(self, thread_id, status, error_type=None):
        self.runs[thread_id].update(status=status, error_type=error_type)

    async def reserve_decision(self, thread_id, approved):
        self.runs[thread_id].update(decision=approved, status="resuming")

    @asynccontextmanager
    async def lock(self, thread_id):
        if thread_id in self.locks:
            raise HTTPException(409, "Workflow is already being resumed")
        self.locks.add(thread_id)
        try:
            yield
        finally:
            self.locks.remove(thread_id)
