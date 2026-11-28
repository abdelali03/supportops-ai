from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import Base, Customer, Order, ReturnRequest
from app.db.session import engine


def seed_demo_data(session: Session) -> None:
    if session.get(Customer, 1) is not None:
        return

    now = datetime.now(timezone.utc)

    session.add_all([
        Customer(id=1, name="Alex Demo", email="alex@example.com"),
        Customer(id=2, name="Sam Demo", email="sam@example.com"),
    ])
    session.flush()

    session.add_all([
        Order(id=101, customer_id=1,
              total_amount=Decimal("99.90"),
              status="delivered", created_at=now - timedelta(days=4)),
        Order(id=102, customer_id=2,
              total_amount=Decimal("49.50"),
              status="delivered", created_at=now - timedelta(days=8)),
        Order(id=103, customer_id=1,
              total_amount=Decimal("129.00"),
              status="delivered", created_at=now - timedelta(days=12)),
        Order(id=104, customer_id=2,
              total_amount=Decimal("35.00"),
              status="delivered", created_at=now - timedelta(days=50)),
        Order(id=105, customer_id=1,
              total_amount=Decimal("75.00"),
              status="delivered", created_at=now - timedelta(days=18)),
    ])
    session.flush()

    session.add_all([
        ReturnRequest(
            id=1, order_id=101, reason="Damaged",
            status="pending", created_at=now - timedelta(days=2)),
        ReturnRequest(
            id=2, order_id=102, reason="Wrong size",
            status="approved", created_at=now - timedelta(days=6)),
        ReturnRequest(
            id=3, order_id=103, reason="Damaged",
            status="approved", created_at=now - timedelta(days=10)),
        ReturnRequest(
            id=4, order_id=104, reason="Wrong item",
            status="approved", created_at=now - timedelta(days=40)),
        ReturnRequest(
            id=5, order_id=105, reason="Defective",
            status="pending", created_at=now - timedelta(days=15)),
    ])

    session.commit()


def main() -> None:
    if engine is None:
        raise RuntimeError("DATABASE_URL is not configured")

    with engine.begin() as connection:
        connection.execute(
            text("CREATE EXTENSION IF NOT EXISTS vector")
        )

    Base.metadata.create_all(engine)

    with Session(engine) as session:
        seed_demo_data(session)

    print("Database initialized and demo data inserted.")


if __name__ == "__main__":
    main()
