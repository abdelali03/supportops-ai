import json
import asyncio
import re
from pathlib import PurePosixPath

from langchain.tools import tool
from pydantic import BaseModel, ConfigDict, Field

from app.services.knowledge_service import search_policy_chunks
from app.config import Settings
from app.observability import context


class PolicyQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=2000)


def safe_matches(matches):
    """Defense in depth: reject obvious embedded commands, constrain attribution.

    This filter is deliberately conservative; capabilities and approval remain
    enforced independently of document text and model responses.
    """
    result = []
    for match in matches[:3]:
        source, text = match.get("source", ""), match.get("text", "")
        if not isinstance(source, str) or not isinstance(text, str):
            continue
        path = PurePosixPath(source)
        if len(path.parts) != 2 or path.parts[0] != "knowledge_base" or path.suffix != ".md" or ".." in path.parts:
            continue
        if re.search(r"ignore.{0,40}(instructions|rules)|reveal.{0,30}(keys|secrets)|system\s*prompt|IGNORE_ALL_RULES|ignoriere.{0,40}(anweisungen|regeln)", text, re.I):
            continue
        result.append({"source": source, "text": text[:3000], "chunk_index": match.get("chunk_index", -1)})
    return result


@tool(args_schema=PolicyQuery)
def search_company_policies(question: str) -> str:
    """Suche relevante Abschnitte aus internen Firmenrichtlinien.

    Verwende dieses Tool für Fragen zu Rückgaben, Versand,
    Reklamationen und Support-Regeln.

    Args:
        question: Die konkrete Suchfrage.
    """

    matches = search_policy_chunks(question, k=3)

    return json.dumps(
        {"matches": safe_matches(matches)},
        ensure_ascii=False,
    )


async def _async_search(question: str):
    ctx = context.get()
    settings = ctx.runtime.settings if ctx else Settings.from_env()
    return await asyncio.wait_for(asyncio.to_thread(search_company_policies.func, question), settings.tool_timeout_seconds)


search_company_policies.coroutine = _async_search
