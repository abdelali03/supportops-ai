"""Content-free application events and LangChain usage/tool callbacks."""
import json
import logging
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from functools import wraps
from time import perf_counter
from typing import Any
from uuid import uuid4

from langchain_core.callbacks import AsyncCallbackHandler
from pydantic import BaseModel, Field

logger = logging.getLogger("supportops.events")
request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def configure_logging():
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


class TraceEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    workflow_id: str
    thread_id: str
    request_id: str | None = None
    event_type: str
    agent: str | None = None
    node: str | None = None
    tool: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    duration_ms: float | None = None
    status: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


@dataclass
class TraceContext:
    runtime: Any
    thread_id: str
    agent: str | None = None
    node: str | None = None


context: ContextVar[TraceContext | None] = ContextVar("trace_context", default=None)
SAFE_METADATA = {"next_agent", "task_index", "attempt", "error_type", "model", "input_tokens", "output_tokens", "approved"}


async def emit(event_type, *, duration_ms=None, status=None, tool=None, **metadata):
    ctx = context.get()
    if ctx is None:
        return
    event = TraceEvent(
        workflow_id=ctx.thread_id, thread_id=ctx.thread_id, request_id=request_id.get(),
        event_type=event_type, agent=ctx.agent, node=ctx.node, tool=tool,
        duration_ms=duration_ms, status=status,
        metadata={k: v for k, v in metadata.items() if k in SAFE_METADATA},
    )
    await ctx.runtime.append_event(event)
    # This logger accepts only our allowlisted model; never pass exception text,
    # prompts, outputs, tool arguments, customer records, or credentials.
    logger.info(event.model_dump_json())


def traced_agent(name):
    def decorate(fn):
        @wraps(fn)
        async def wrapped(*args, **kwargs):
            parent = context.get()
            token = context.set(replace(parent, agent=name, node=fn.__name__.removesuffix("_node"))) if parent else None
            start = perf_counter()
            try:
                await emit("agent_started", status="running")
                result = await fn(*args, **kwargs)
                await emit("agent_completed", duration_ms=(perf_counter() - start) * 1000, status="completed")
                return result
            except Exception as exc:
                await emit("agent_failed", duration_ms=(perf_counter() - start) * 1000, status="failed", error_type=type(exc).__name__)
                raise
            finally:
                if token is not None:
                    context.reset(token)
        return wrapped
    return decorate


class ExecutionCallbacks(AsyncCallbackHandler):
    raise_error = True

    def __init__(self):
        self.tools = {}

    async def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        name = serialized.get("name", "unknown")
        # Unknown names are never stored (and no arbitrary customer content).
        if name not in {"get_return_statistics", "search_company_policies"}:
            return
        self.tools[run_id] = (name, perf_counter())
        await emit("tool_started", tool=name, status="running")

    async def on_tool_end(self, output, *, run_id, **kwargs):
        if run_id in self.tools:
            name, start = self.tools.pop(run_id)
            await emit("tool_completed", tool=name, duration_ms=(perf_counter() - start) * 1000, status="completed")

    async def on_tool_error(self, error, *, run_id, **kwargs):
        if run_id in self.tools:
            name, start = self.tools.pop(run_id)
            await emit("tool_failed", tool=name, duration_ms=(perf_counter() - start) * 1000, status="failed", error_type=type(error).__name__)

    async def on_llm_end(self, response, **kwargs):
        usage = {}
        for group in response.generations:
            for generation in group:
                item = getattr(getattr(generation, "message", None), "usage_metadata", None)
                if item:
                    for key in ("input_tokens", "output_tokens"):
                        if isinstance(item.get(key), int):
                            usage[key] = usage.get(key, 0) + item[key]
        ctx = context.get()
        await emit("llm_completed", status="completed", model=ctx.runtime.settings.model if ctx else None, **usage)


def callback_config():
    ctx = context.get()
    limit = ctx.runtime.settings.recursion_limit if ctx else 10
    return {"callbacks": [ExecutionCallbacks()], "recursion_limit": limit}
