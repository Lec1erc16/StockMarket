"""委托/成交订单实体。"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from datetime import datetime
from enum import Enum

from .trade import TradeType


class OrderDirection(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"      # v1.0 市价即时成交，恒 FILLED
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


@dataclass
class Order:
    id: int
    user_id: int
    stock_id: int
    direction: OrderDirection
    trade_type: TradeType
    price: Decimal
    qty: int
    fee: Decimal = Decimal(0)
    net_amount: Decimal = Decimal(0)
    status: OrderStatus = OrderStatus.FILLED
    created_at: datetime | None = None
    trade_date: date | None = None
    tick_no: int = 0
