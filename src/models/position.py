"""持仓实体。"""

from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime
from enum import Enum


class PositionType(str, Enum):
    LONG = "LONG"          # v1.0 现金买入持仓
    FINANCE = "FINANCE"    # [v2.0 预留] 融资买入
    SHORT = "SHORT"        # [v2.0 预留] 融券卖出


@dataclass
class Position:
    user_id: int
    stock_id: int
    qty: int
    avg_cost: Decimal
    position_type: PositionType = PositionType.LONG
    loan_amount: Decimal = Decimal(0)        # [v2.0 预留] 融资负债本金
    interest_accrued: Decimal = Decimal(0)  # [v2.0 预留] 累计利息
    updated_at: datetime | None = None

    @property
    def market_value(self) -> Decimal:
        """持仓市值（需外部注入现价，此处仅占位）。"""
        return self.avg_cost * self.qty
