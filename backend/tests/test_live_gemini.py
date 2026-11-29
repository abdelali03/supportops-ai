"""Opt-in, billed provider smoke test; excluded from normal deterministic runs."""
import asyncio
import os

import pytest
from langchain_core.messages import HumanMessage

from app.llm import get_llm


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE_GEMINI_TESTS") != "1", reason="Opt-in real Gemini test")
def test_live_gemini_response():
    result = asyncio.run(get_llm().ainvoke([HumanMessage(content="Reply with OK.")]))
    assert result.content
