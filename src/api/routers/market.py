"""Stock quotes and market control routes."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from src.api.deps import admin_user, current_user, get_db
from src.api.schemas.admin import MarketControlIn
from src.api.schemas.common import success
from src.api.schemas.market import MarketStatusOut, QuoteOut, QuoteTickOut, StockOut
from src.dao import MarketStateDao, QuoteDao, QuoteTickDao, StockDao
from src.models import User
from src.services.market_engine import MarketStateError


router = APIRouter(tags=["行情"])


def _market_status(state) -> MarketStatusOut:
    return MarketStatusOut(
        trade_date=state.trade_date,
        phase=state.phase.value,
        run_mode=state.run_mode.value,
        current_tick=state.current_tick,
        can_trade=(state.phase.value == "TRADING" and state.run_mode.value == "RUNNING"),
        next_action_at=state.next_action_at,
        remaining_wait_ms=state.remaining_wait_ms,
        version=state.version,
    )


def _stock_out(stock) -> StockOut:
    change = Decimal(0)
    if stock.prev_close:
        change = (
            (stock.current_price - stock.prev_close) / stock.prev_close * Decimal(100)
        ).quantize(Decimal("0.01"))
    return StockOut(
        id=stock.id,
        code=stock.code,
        name=stock.name,
        industry=stock.industry,
        price=stock.current_price,
        prev_close=stock.prev_close,
        change_pct=change,
    )


@router.get("/stocks")
def list_stocks(
    _: User = Depends(current_user), conn=Depends(get_db)
) -> dict:
    return success([_stock_out(s).model_dump() for s in StockDao(conn).list_all()])


@router.get("/stocks/{stock_id}")
def stock_detail(
    stock_id: int, _: User = Depends(current_user), conn=Depends(get_db)
) -> dict:
    stock = StockDao(conn).find_by_id(stock_id)
    if not stock:
        raise HTTPException(status_code=404, detail="股票不存在")
    return success(_stock_out(stock).model_dump())


@router.get("/stocks/{stock_id}/kline")
def stock_kline(
    stock_id: int,
    limit: int = Query(30, ge=1, le=365),
    _: User = Depends(current_user),
    conn=Depends(get_db),
) -> dict:
    if not StockDao(conn).find_by_id(stock_id):
        raise HTTPException(status_code=404, detail="股票不存在")
    rows = reversed(QuoteDao(conn).find_history(stock_id, limit))
    data = [
        QuoteOut(
            trade_date=q.trade_date,
            open=q.open,
            high=q.high,
            low=q.low,
            close=q.close,
            volume=q.volume,
        ).model_dump()
        for q in rows
    ]
    return success(data)


@router.get("/stocks/{stock_id}/ticks")
def stock_ticks(
    stock_id: int,
    trade_date: date | None = None,
    _: User = Depends(current_user),
    conn=Depends(get_db),
) -> dict:
    if not StockDao(conn).find_by_id(stock_id):
        raise HTTPException(status_code=404, detail="股票不存在")
    target_date = trade_date or MarketStateDao(conn).get().trade_date
    items = [
        QuoteTickOut(
            tick_no=tick.tick_no,
            price=tick.price,
            limit_state=tick.limit_state.value,
            occurred_at=tick.occurred_at,
        ).model_dump()
        for tick in QuoteTickDao(conn).find_by_stock_date(stock_id, target_date)
    ]
    return success({"stock_id": stock_id, "trade_date": target_date, "items": items})


@router.get("/market/status")
def market_status(
    _: User = Depends(current_user), conn=Depends(get_db)
) -> dict:
    return success(_market_status(MarketStateDao(conn).get()).model_dump())


@router.post("/market/control")
def control_market(
    body: MarketControlIn,
    request: Request,
    _: User = Depends(admin_user),
) -> dict:
    engine = request.app.state.market_engine
    try:
        state = getattr(engine, body.action)()
    except MarketStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if state is None:
        state = engine.status()
    return success({
        "action": body.action,
        "market": _market_status(state).model_dump(),
    })
