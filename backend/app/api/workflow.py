import asyncio
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from langgraph.types import Command
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field

from app.runtime import get_runtime
from app.schemas.workflow import WorkflowResponse
from app.security import get_principal
from app.observability import TraceContext, context, emit

router = APIRouter(prefix="/workflow", tags=["Workflow"])


class WorkflowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=3, max_length=2000)


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    thread_id: UUID
    approved: bool = Field(strict=True)


def initial_state(message: str) -> dict:
    return {"user_request": message, "tasks": [], "task_index": 0, "results": [],
            "agents_used": [], "tools_used": [], "sources": [], "email_draft": None,
            "status": "running", "reply": ""}


def build_response(state: dict, thread_id: str) -> WorkflowResponse:
    return WorkflowResponse(thread_id=thread_id, **{
        key: state.get(key, default) for key, default in {
            "status": "failed", "reply": "", "agents_used": [], "tools_used": [],
            "sources": [], "chart": None, "email_draft": None,
        }.items()
    })


def graph_config(runtime, thread_id):
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": runtime.settings.recursion_limit}


async def execute(runtime, thread_id, value):
    token = context.set(TraceContext(runtime, thread_id))
    start = perf_counter()
    try:
        await emit("workflow_started" if isinstance(value, dict) else "workflow_resumed", status="running")
        with tracing_context(enabled=False):
            async with asyncio.timeout(runtime.settings.workflow_timeout_seconds):
                await runtime.graph.ainvoke(value, config=graph_config(runtime, thread_id), durability="sync")
                snapshot = await runtime.graph.aget_state(graph_config(runtime, thread_id))
        await runtime.update_run(thread_id, snapshot.values["status"])
        await emit("workflow_interrupted" if snapshot.next else "workflow_completed", status=snapshot.values["status"], duration_ms=(perf_counter() - start) * 1000)
        return build_response(snapshot.values, thread_id)
    except Exception as exc:
        await runtime.update_run(thread_id, "failed", type(exc).__name__)
        await emit("workflow_failed", status="failed", error_type=type(exc).__name__, duration_ms=(perf_counter() - start) * 1000)
        raise HTTPException(502, {"code": "workflow_failed", "message": "Workflow execution failed", "thread_id": thread_id}) from None
    finally:
        context.reset(token)


@router.post("/run", response_model=WorkflowResponse)
async def run_workflow(request: WorkflowRequest, runtime=Depends(get_runtime), owner=Depends(get_principal)):
    thread_id = str(uuid4())
    await runtime.create_run(thread_id, owner)
    return await execute(runtime, thread_id, initial_state(request.message))


@router.get("/{thread_id}", response_model=WorkflowResponse)
async def read_workflow(thread_id: UUID, runtime=Depends(get_runtime), owner=Depends(get_principal)):
    key = str(thread_id)
    run = await runtime.owned_run(key, owner)
    snapshot = await runtime.graph.aget_state(graph_config(runtime, key))
    state = dict(snapshot.values)
    if run["status"] == "failed":
        state.update(status="failed", reply="Workflow execution failed")
    return build_response(state, key)


@router.post("/approve", response_model=WorkflowResponse)
async def approve_workflow(request: ApprovalRequest, runtime=Depends(get_runtime), owner=Depends(get_principal)):
    thread_id = str(request.thread_id)
    await runtime.owned_run(thread_id, owner)
    async with runtime.lock(thread_id):
        run = await runtime.owned_run(thread_id, owner)
        if run["status"] in {"failed", "approved", "rejected", "completed"}:
            raise HTTPException(409, "Workflow is not awaiting approval")
        if run["decision"] is not None and run["decision"] != request.approved:
            raise HTTPException(409, "A different approval decision is already recorded")
        snapshot = await runtime.graph.aget_state(graph_config(runtime, thread_id))
        if not snapshot.values:
            raise HTTPException(404, "Workflow not found")
        if not snapshot.next:
            await runtime.update_run(thread_id, snapshot.values["status"])
            raise HTTPException(409, "Workflow is already completed")
        if "approval" not in snapshot.next and run["decision"] is None:
            raise HTTPException(409, "Workflow is not awaiting approval")
        await runtime.reserve_decision(thread_id, request.approved)
        token = context.set(TraceContext(runtime, thread_id))
        try:
            await emit("approval_received", approved=request.approved, status="resuming")
        finally:
            context.reset(token)
        value = Command(resume={"approved": request.approved}) if "approval" in snapshot.next else None
        return await execute(runtime, thread_id, value)


@router.get("/{thread_id}/trace")
async def workflow_trace(thread_id: UUID, after: int = Query(0, ge=0), limit: int = Query(1000, ge=1, le=1000),
                         runtime=Depends(get_runtime), owner=Depends(get_principal)):
    await runtime.owned_run(str(thread_id), owner)
    events = await runtime.events(str(thread_id), after, limit)
    return {"thread_id": str(thread_id), "events": events, "next_cursor": events[-1]["sequence"] if events else after}
