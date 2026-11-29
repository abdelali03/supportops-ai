"""One bounded retry layer, only for read-only or draft-only agent invocations."""
import asyncio
import random

import httpx
from langchain_core.exceptions import ModelError
from langsmith import tracing_context

from app.config import Settings
from app.observability import context, emit


def transient(exc):
    if isinstance(exc, (TimeoutError, ConnectionError, httpx.TransportError)):
        return True
    if isinstance(exc, ModelError):
        return bool(getattr(exc, "is_retryable", False))
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    return status in (408, 429, 500, 502, 503, 504)


async def invoke_readonly(operation, *, settings=None, sleep=asyncio.sleep, jitter=random.uniform):
    ctx = context.get()
    settings = settings or (ctx.runtime.settings if ctx else Settings.from_env())
    for attempt in range(1, settings.retry_attempts + 1):
        try:
            with tracing_context(enabled=False):
                async with asyncio.timeout(settings.llm_timeout_seconds):
                    return await operation()
        except Exception as exc:
            if not transient(exc) or attempt == settings.retry_attempts:
                raise
            await emit("retry_scheduled", status="retrying", attempt=attempt + 1, error_type=type(exc).__name__)
            await sleep(jitter(0, min(settings.retry_base_seconds * 2 ** (attempt - 1), 10)))
