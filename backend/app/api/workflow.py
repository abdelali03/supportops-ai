import logging
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.graph.workflow import get_workflow
from app.schemas.workflow import WorkflowResponse
from langgraph.types import Command

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/workflow", tags=["Workflow"])


class WorkflowRequest(BaseModel):
    message: str = Field(min_length=3, max_length=2000)


class ApprovalRequest(BaseModel):
    thread_id: str
    approved: bool


def initial_state(message: str) -> dict:
    return {
        "user_request": message,
        "tasks": [],
        "task_index": 0,
        "results": [],
        "agents_used": [],
        "tools_used": [],
        "sources": [],
        "email_draft": None,
        "status": "completed",
        "reply": "",
    }


def build_response(state: dict, thread_id: str) -> WorkflowResponse:
    return WorkflowResponse(
        thread_id=thread_id,
        status=state.get("status", "completed"),
        reply=state.get("reply", ""),
        agents_used=state.get("agents_used", []),
        tools_used=state.get("tools_used", []),
        sources=state.get("sources", []),
        email_draft=state.get("email_draft"),
    )


@router.post("/run", response_model=WorkflowResponse)
async def run_workflow(request: WorkflowRequest):
    thread_id = str(uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    try:
        graph = get_workflow()

        await graph.ainvoke(
            initial_state(request.message),
            config=config,
        )

        snapshot = await graph.aget_state(config)

        return build_response(snapshot.values, thread_id)

    except Exception as exc:
        logger.exception("Workflow execution failed")
        raise HTTPException(
            status_code=502,
            detail="Workflow failed",
        ) from exc


@router.post("/approve", response_model=WorkflowResponse)
async def approve_workflow(request: ApprovalRequest):
    config = {
        "configurable": {
            "thread_id": request.thread_id
        }
    }

    graph = get_workflow()
    snapshot = await graph.aget_state(config)

    if not snapshot.values:
        raise HTTPException(
            status_code=404,
            detail="Workflow not found",
        )

    if "approval" not in snapshot.next:
        raise HTTPException(
            status_code=409,
            detail="Workflow is not awaiting approval",
        )

    try:
        await graph.ainvoke(
            Command(resume={"approved": request.approved}),
            config=config,
        )

        updated = await graph.aget_state(config)

        return build_response(updated.values, request.thread_id)

    except Exception as exc:
        logger.exception("Workflow approval failed")
        raise HTTPException(
            status_code=502,
            detail="Approval processing failed",
        ) from exc
