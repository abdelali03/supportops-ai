import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")


@lru_cache(maxsize=1)
def get_llm():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing")

    return ChatGoogleGenerativeAI(
        model=os.getenv(
            "GEMINI_MODEL", "gemini-3.1-flash-lite"
        ),
        api_key=api_key,
        temperature=0.1,
        max_retries=1,
    )
