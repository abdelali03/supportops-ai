from typing import Literal

from pydantic import BaseModel, Field


class AgentTask(BaseModel):
    agent: Literal["analytics", "knowledge", "email"]
    instruction: str = Field(min_length=3)


class SupervisorPlan(BaseModel):
    tasks: list[AgentTask]


class EmailDraft(BaseModel):
    subject: str = Field(min_length=3)
    body: str = Field(min_length=10)
    to: str | None = None


class WorkflowResponse(BaseModel):
    thread_id: str
    status: Literal[
        "completed", "pending_approval", "approved", "rejected"
    ]
    reply: str
    agents_used: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    email_draft: EmailDraft | None = None
