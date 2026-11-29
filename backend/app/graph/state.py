from typing import Any, TypedDict


class SupportState(TypedDict, total=False):
    user_request: str

    tasks: list[dict[str, str]]
    task_index: int
    next_agent: str

    results: list[dict[str, Any]]
    agents_used: list[str]
    tools_used: list[str]
    sources: list[str]

    chart: dict[str, Any] | None
    email_draft: dict[str, Any] | None

    status: str
    reply: str
