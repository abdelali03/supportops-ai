import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_postgres import PGVector
from app.db.session import read_connection_options
from google.genai.types import HttpOptions, HttpRetryOptions

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")


class BoundedEmbeddings(GoogleGenerativeAIEmbeddings):
    def _build_config(self, **kwargs):
        # The installed integration exposes no effective request timeout field;
        # configure its SDK request explicitly, without an extra retry layer.
        config = super()._build_config(**kwargs)
        return config.model_copy(update={"http_options": HttpOptions(
            timeout=int(float(os.getenv("TOOL_TIMEOUT_SECONDS", "20")) * 1000),
            retry_options=HttpRetryOptions(attempts=1),
        )})


@lru_cache(maxsize=1)
def get_embeddings():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing")

    return BoundedEmbeddings(
        model="gemini-embedding-001",
        google_api_key=api_key,
        output_dimensionality=768,
        client_args={"timeout": float(os.getenv("TOOL_TIMEOUT_SECONDS", "20"))},
    )


@lru_cache(maxsize=1)
def get_vector_store():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL is missing")

    return PGVector(
        embeddings=get_embeddings(),
        collection_name="supportops_policies",
        connection=database_url,
        embedding_length=768,
        use_jsonb=True,
        engine_args={"pool_pre_ping": True, "pool_timeout": 10, "connect_args": read_connection_options(database_url)},
    )
