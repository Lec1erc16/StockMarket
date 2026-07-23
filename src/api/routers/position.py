"""Position and account asset routes."""

from decimal import Decimal

from fastapi import APIRouter, Depends

from src.api.deps import current_user, get_db
from src.api.schemas.common import success
from src.api.schemas.trade import AssetOut, PositionOut
from src.config import app_config
from src.dao import PositionDao, StockDao
from src.models import User
from src.services import AssetCalculator


router = APIRouter(tags=["持仓与资产"])


@router.get("/positions")
def positions(user: User = Depends(current_user), conn=Depends(get_db)) -> dict:
    stocks = {s.id: s for s in StockDao(conn).list_all()}
    data = []
    for position in PositionDao(conn).list_by_user(user.id):
        stock = stocks.get(position.stock_id)
        if not stock:
            continue
        value = stock.current_price * position.qty
        data.append(
            PositionOut(
                stock_id=stock.id,
                code=stock.code,
                name=stock.name,
                qty=position.qty,
                avg_cost=position.avg_cost,
                current_price=stock.current_price,
                market_value=value,
                unrealized_pnl=(stock.current_price - position.avg_cost) * position.qty,
                position_type=position.position_type.value,
            ).model_dump()
        )
    return success(data)


@router.get("/assets")
def assets(user: User = Depends(current_user), conn=Depends(get_db)) -> dict:
    calc = AssetCalculator(conn)
    total = calc.total_assets(user.id)
    liabilities = calc.total_liabilities(user.id)
    payload = AssetOut(
        cash=calc.cash(user.id),
        total_assets=total,
        total_liabilities=liabilities,
        net_assets=total - liabilities,
        margin_ratio=calc.margin_ratio(user.id),
        roi=((total - app_config.init_cash) / app_config.init_cash * Decimal(100)),
    )
    return success(payload.model_dump())
