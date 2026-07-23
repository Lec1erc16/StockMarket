"""Market API schemas."""

from decimal import Decimal

from pydantic import BaseModel


class StockOut(BaseModel):
    id: int
    code: str
    name: str
    industry: str
    price: Decimal
    prev_close: Decimal
    change_pct: Decimal


class QuoteOut(BaseModel):
    trade_date: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
