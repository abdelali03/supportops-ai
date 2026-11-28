from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.analytics_service import get_return_summary

router = APIRouter(prefix="/analytics", tags=["Analytics"])

class ReasonCount(BaseModel):
    reason: str
    count: int

class ReturnsSummary(BaseModel):
    days: int
    total_returns: int
    breakdown: list[ReasonCount]

@router.get("/returns", response_model=ReturnsSummary)
def get_return_statistics(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
):
    return get_return_summary(db, days)
