from langchain.tools import tool
from sqlalchemy.orm import Session

from app.db.session import engine
from app.services.analytics_service import get_return_summary

@tool
def get_return_statistics(days: int) -> dict:
    """Liefert echte Rückgabestatistiken der letzten N Tage.

    Args:
        days: Zeitraum in Tagen, zwischen 1 und 365.
    """

    if not 1 <= days <= 365:
        raise ValueError("days must be between 1 and 365")

    if engine is None:
        raise RuntimeError("Database is not configured")

    with Session(engine) as db:
        return get_return_summary(db, days)
