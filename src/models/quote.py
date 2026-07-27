"""行情（每日开高低收）实体。"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum


class QuoteStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


@dataclass
class Quote:
    id: int
    stock_id: int
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int = 0
    tick_count: int = 0
    status: QuoteStatus = QuoteStatus.OPEN
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    updated_at: datetime | None = None
