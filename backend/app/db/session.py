import os
from pathlib import Path
from collections.abc import Iterator

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")

engine = (
    create_engine(DATABASE_URL, pool_pre_ping=True)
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
        yield session
