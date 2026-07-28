"""Cash order routes."""

from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.deps import current_user, get_db, tradable_user
from src.api.schemas.common import success
from src.api.schemas.trade import OrderIn, OrderOut
from src.dao import OrderDao
from src.models import OrderDirection, User
from src.services import AssetCalculator, TradeCommand, TradeService


router = APIRouter(prefix="/orders", tags=["交易"])


@router.post("")
def create_order(
    body: OrderIn, user: User = Depends(tradable_user), conn=Depends(get_db)
) -> dict:
    command = TradeCommand(
        direction=OrderDirection(body.direction),
        stock_id=body.stock_id,
        qty=body.qty,
    )
    result = TradeService(conn).execute_trade(user.id, command)
    if not result.success:
        raise HTTPException(status_code=400, detail=result.errors)
    payload = OrderOut(
        order_id=result.order_id,
        net_amount=result.net_amount,
        fee=result.fee,
        total_assets=AssetCalculator(conn).total_assets(user.id),
    )
    return success(payload.model_dump())


@router.get("")
def list_orders(
    limit: int = Query(50, ge=1, le=500),
    user: User = Depends(current_user),
    conn=Depends(get_db),
) -> dict:
    rows = OrderDao(conn).list_by_user(user.id, limit)
    data = [
        {
            "id": row.id,
            "stock_id": row.stock_id,
            "direction": row.direction.value,
            "trade_type": row.trade_type.value,
            "price": row.price,
            "qty": row.qty,
            "fee": row.fee,
            "net_amount": row.net_amount,
            "status": row.status.value,
            "created_at": row.created_at,
        }
        for row in rows
    ]
    return success(data)
