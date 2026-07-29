"""交易实体与交易类型枚举。"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from datetime import datetime
from enum import Enum


class TradeType(str, Enum):
    CASH = "CASH"              # v1.0 现金交易
    FINANCE = "FINANCE"        # [v2.0 预留] 融资买入
    SHORT = "SHORT"            # [v2.0 预留] 融券卖出
    LIQUIDATION = "LIQUIDATION"  # 破产清算


@dataclass
class TradeLog:
    id: int
    user_id: int
    stock_id: int
    direction: str
    trade_type: TradeType
    price: Decimal
    qty: int
    fee: Decimal
    net_amount: Decimal
    total_assets: Decimal
    total_liabilities: Decimal = Decimal(0)  # [v2.0 预留] v1.0 恒 0
    trade_date: date | None = None
    tick_no: int = 0
    created_at: datetime | None = None
