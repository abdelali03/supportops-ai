import os
from pathlib import Path
from collections.abc import Iterator

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy import text
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")


def read_connection_options(url):
    if url and url.startswith("postgresql"):
        timeout = int(os.getenv("DB_TIMEOUT_SECONDS", "10"))
        return {"connect_timeout": timeout, "options": f"-c statement_timeout={timeout * 1000}"}
    return {}


def make_readonly(db):
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SET TRANSACTION READ ONLY"))

engine = (
    create_engine(DATABASE_URL, pool_pre_ping=True, pool_timeout=10, connect_args=read_connection_options(DATABASE_URL))
    if DATABASE_URL
    else None
)


def get_db() -> Iterator[Session]:
    if engine is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured",
        )

    with Session(engine) as session:
        make_readonly(session)
        yield session
