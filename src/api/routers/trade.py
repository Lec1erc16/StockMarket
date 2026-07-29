"""Cash order routes."""

from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.deps import current_user, get_db
from src.api.schemas.common import success
from src.api.schemas.trade import OrderIn, OrderOut
from src.dao import OrderDao
from src.models import OrderDirection, User
from src.services import TradeCommand, TradeService


router = APIRouter(prefix="/orders", tags=["交易"])


@router.post("")
def create_order(
    body: OrderIn, user: User = Depends(current_user), conn=Depends(get_db)
) -> dict:
    command = TradeCommand(
        direction=OrderDirection(body.direction),
        stock_id=body.stock_id,
        qty=body.qty,
    )
    result = TradeService(conn).execute_trade(user.id, command)
    if not result.success:
        status_code = 400
        if result.errors == ["行情服务不可用，暂不能交易"]:
            status_code = 503
        elif result.errors == ["行情繁忙，请稍后重试"]:
            status_code = 503
        elif result.errors == ["行情服务已切换，请重新下单"]:
            status_code = 409
        raise HTTPException(status_code=status_code, detail=result.errors)
    payload = OrderOut(
        order_id=result.order_id,
        net_amount=result.net_amount,
        fee=result.fee,
        total_assets=result.total_assets,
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
