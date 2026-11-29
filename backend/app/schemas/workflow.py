from typing import Literal

from pydantic import BaseModel, Field, model_validator


class AgentTask(BaseModel):
    agent: Literal["analytics", "knowledge", "email"]
    instruction: str = Field(min_length=3, max_length=2000)


class SupervisorPlan(BaseModel):
    tasks: list[AgentTask] = Field(max_length=3)


class EmailDraft(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=10, max_length=10000)
    to: str | None = Field(default=None, max_length=320)



class ChartPoint(BaseModel):
    label: str
    value: int = Field(ge=0)


class ChartData(BaseModel):
    title: str
    days: int = Field(ge=1)
    total: int = Field(ge=0)
    points: list[ChartPoint]

    @model_validator(mode="after")
    def consistent_total(self):
        if sum(point.value for point in self.points) != self.total:
            raise ValueError("Chart total must equal the sum of points")
        return self


class WorkflowResponse(BaseModel):
    thread_id: str
    status: Literal[
        "running", "completed", "pending_approval", "approved", "rejected", "failed", "unsupported"
    ]
    reply: str
    agents_used: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    chart: ChartData | None = None
    email_draft: EmailDraft | None = None
