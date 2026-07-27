"""行情（每日开高低收）实体。"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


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
