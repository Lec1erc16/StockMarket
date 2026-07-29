"""Market API schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class StockOut(BaseModel):
    id: int
    code: str
    name: str
    industry: str | None
    price: Decimal
    prev_close: Decimal
    change_pct: Decimal


class QuoteOut(BaseModel):
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


class QuoteTickOut(BaseModel):
    tick_no: int
    price: Decimal
    limit_state: Literal["NONE", "UP", "DOWN"]
    occurred_at: datetime | None


class MarketStatusOut(BaseModel):
    trade_date: date
    phase: Literal["PRE_OPEN", "TRADING", "CLOSING", "CLOSED"]
    run_mode: Literal["RUNNING", "PAUSED"]
    current_tick: int
    tick_count: int = 10
    can_trade: bool
    next_action_at: datetime | None
    remaining_wait_ms: int | None
    version: int
