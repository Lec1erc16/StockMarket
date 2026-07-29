"""Intraday quote tick DTOs."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum


class LimitState(str, Enum):
    NONE = "NONE"
    UP = "UP"
    DOWN = "DOWN"


@dataclass
class QuoteTick:
    id: int
    stock_id: int
    trade_date: date
    tick_no: int
    price: Decimal
    limit_state: LimitState = LimitState.NONE
    occurred_at: datetime | None = None
