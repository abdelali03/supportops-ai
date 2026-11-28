from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base, Customer, Order, ReturnRequest
from app.services.analytics_service import get_return_summary

def test_return_statistics():
    test_engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(test_engine)

    now = datetime.now(timezone.utc)

    with Session(test_engine) as db:
        db.add(
            Customer(
                id=1,
                name="Test Customer",
                email="test@example.com",
            )
        )
        db.flush()

        db.add(
            Order(
                id=101,
                customer_id=1,
                total_amount=Decimal("99.90"),
                status="delivered",
                created_at=now,
            )
        )
        db.flush()

        db.add_all([
            ReturnRequest(
                order_id=101,
                reason="Damaged",
                status="pending",
                created_at=now - timedelta(days=2),
            ),
            ReturnRequest(
                order_id=101,
                reason="Wrong size",
                status="pending",
                created_at=now - timedelta(days=50),
            ),
        ])
        db.commit()

        result = get_return_summary(db, 30)

    assert result["total_returns"] == 1
    assert result["breakdown"] == [
        {"reason": "Damaged", "count": 1}
    ]

    test_engine.dispose()

def test_invalid_days():
    with pytest.raises(ValueError):
        get_return_summary(None, 500)
