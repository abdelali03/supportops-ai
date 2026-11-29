import json
import asyncio

from langchain.tools import tool
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field

from app.db.session import engine
from app.db.session import make_readonly
from app.services.analytics_service import get_return_summary
from app.config import Settings
from app.observability import context


class StatisticsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: int = Field(ge=1, le=365, strict=True)


@tool(args_schema=StatisticsInput)
def get_return_statistics(days: int) -> str:
    """Liefert echte Rückgabestatistiken der letzten N Tage.

    Args:
        days: Zeitraum in Tagen, zwischen 1 und 365.
    """

    if not 1 <= days <= 365:
        raise ValueError("days must be between 1 and 365")

    if engine is None:
        raise RuntimeError("Database is not configured")

    with Session(engine) as db:
        make_readonly(db)
        statistics = get_return_summary(db, days)

    return json.dumps(statistics, ensure_ascii=False)


async def _async_statistics(days: int):
    ctx = context.get()
    settings = ctx.runtime.settings if ctx else Settings.from_env()
    return await asyncio.wait_for(asyncio.to_thread(get_return_statistics.func, days), settings.tool_timeout_seconds)


get_return_statistics.coroutine = _async_statistics
