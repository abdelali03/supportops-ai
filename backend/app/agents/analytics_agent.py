import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.tools.analytics_tools import get_return_statistics

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

@lru_cache(maxsize=1)
def get_analytics_agent():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing")

    model = ChatGoogleGenerativeAI(
        model=os.getenv(
            "GEMINI_MODEL",
            "gemini-3.1-flash-lite",
        ),
        api_key=api_key,
        temperature=0.1,
        max_retries=1,
    )

    return create_agent(
        model=model,
        tools=[get_return_statistics],
        system_prompt="""
Du bist der Analytics Agent von SupportOps AI.

Deine Aufgabe ist die Analyse von Geschäftsdaten.

Regeln:
- Verwende bei Fragen zu Rückgabezahlen immer
  das Tool get_return_statistics.
- Erfinde niemals Geschäftszahlen.
- Verwende ausschließlich bestätigte Tool-Ergebnisse.
- Erkläre die Ergebnisse verständlich auf Deutsch.
- Wenn Daten fehlen, sage das ausdrücklich.
- Du darfst keine Datenbankdaten verändern.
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

    result = await agent.ainvoke(
        {
            "messages": [
                {"role": "user", "content": question}
            ]
        },
        config={"recursion_limit": 10},
    )

    messages = result["messages"]
    last_message = messages[-1]

    tools_used = [
        message.name or "unknown_tool"
        for message in messages
        if isinstance(message, ToolMessage)
    ]

    return {
        "reply": extract_text(last_message.content),
        "mode": "analytics_agent",
        "tools_used": tools_used,
    }
