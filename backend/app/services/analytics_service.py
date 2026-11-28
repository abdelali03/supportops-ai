from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import ReturnRequest

def get_return_summary(db: Session, days: int) -> dict:
    """Berechnet Rückgabestatistiken aus PostgreSQL."""

    if not 1 <= days <= 365:
        raise ValueError("days must be between 1 and 365")

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    statement = (
        select(
            ReturnRequest.reason,
            func.count(ReturnRequest.id).label("count"),
        )
        .where(ReturnRequest.created_at >= cutoff)
        .group_by(ReturnRequest.reason)
        .order_by(
            func.count(ReturnRequest.id).desc(),
            ReturnRequest.reason.asc(),
        )
    )

    rows = db.execute(statement).all()

    breakdown = [
        {"reason": reason, "count": count}
        for reason, count in rows
    ]

    return {
        "days": days,
        "total_returns": sum(item["count"] for item in breakdown),
        "breakdown": breakdown,
    }
