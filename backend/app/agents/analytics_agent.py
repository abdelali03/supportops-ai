import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field, ValidationError, model_validator

from app.tools.analytics_tools import get_return_statistics
from app.observability import callback_config
from app.llm import get_llm
from app.reliability import invoke_readonly


PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")


class ReasonCount(BaseModel):
    reason: str
    count: int = Field(ge=0)


class ReturnStatistics(BaseModel):
    days: int = Field(ge=1, le=365)
    total_returns: int = Field(ge=0)
    breakdown: list[ReasonCount]

    @model_validator(mode="after")
    def consistent_total(self):
        if self.total_returns != sum(item.count for item in self.breakdown):
            raise ValueError("Statistics total must equal breakdown")
        return self


@lru_cache(maxsize=1)
def get_analytics_agent():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing")

    model = get_llm()

    return create_agent(
        model=model,
        tools=[get_return_statistics],
        system_prompt="""
Du bist der Analytics Agent von SupportOps AI.

- Bei Rückgabezahlen immer get_return_statistics verwenden.
- Verwende ausschließlich echte Tool-Ergebnisse.
- Erfinde keine Geschäftszahlen.
- Antworte verständlich auf Deutsch.
- Du darfst Datenbankdaten nicht verändern.
""",
    )


def extract_text(content) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        return "\n".join(
            part["text"]
            for part in content
            if isinstance(part, dict)
            and part.get("type") == "text"
            and isinstance(part.get("text"), str)
        )

    return str(content)


async def ask_analytics_agent(question: str) -> dict:
    agent = get_analytics_agent()

    result = await invoke_readonly(lambda: agent.ainvoke(
        {
            "messages": [
                {"role": "user", "content": question}
            ]
        },
        config=callback_config(),
    ))

    messages = result["messages"]
    tools_used = []
    analytics_data = None

    for message in messages:
        if not isinstance(message, ToolMessage):
            continue

        if message.name != "get_return_statistics" or message.status == "error":
            raise ValueError("Analytics tool execution failed")

        tools_used.append(message.name or "unknown_tool")

        if message.name == "get_return_statistics":
            if not isinstance(message.content, str):
                continue

            try:
                statistics = ReturnStatistics.model_validate_json(
                    message.content
                )
                analytics_data = statistics.model_dump()
            except ValidationError:
                raise ValueError("Invalid analytics tool output") from None

    return {
        "reply": (
            f"Rückgaben der letzten {analytics_data['days']} Tage: {analytics_data['total_returns']}.\n" +
            "\n".join(f"{item['reason']}: {item['count']}" for item in analytics_data['breakdown'])
            if analytics_data is not None else "Es liegen keine verifizierten Analysedaten vor."
        ),
        "mode": "analytics_agent",
        "tools_used": tools_used,
        "analytics_data": analytics_data,
    }
