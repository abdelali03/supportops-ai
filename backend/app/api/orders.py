from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer, Order
from app.db.session import get_db

router = APIRouter(prefix="/orders", tags=["Orders"])


class OrderResponse(BaseModel):
    id: int
    customer_name: str
    total_amount: str
    status: str


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: int = Path(ge=1),
    db: Session = Depends(get_db),
):
    statement = (
        select(Order, Customer)
        .join(Customer, Order.customer_id == Customer.id)
        .where(Order.id == order_id)
    )

    result = db.execute(statement).first()

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    order, customer = result

    return OrderResponse(
        id=order.id,
        customer_name=customer.name,
        total_amount=str(order.total_amount),
        status=order.status,
    )
