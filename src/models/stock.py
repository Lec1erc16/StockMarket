"""股票实体。"""

from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime


@dataclass
class Stock:
    id: int
    code: str
    name: str
    industry: str
    current_price: Decimal
    init_price: Decimal
    mu: Decimal          # 漂移率
    sigma: Decimal       # 波动率
    prev_close: Decimal  # 前收盘价（涨跌停基准）
    updated_at: datetime | None = None

    def limit_up(self, daily_limit: Decimal) -> Decimal:
        """涨停价 = 前收盘 × (1 + 涨跌停幅度)。"""
        return (self.prev_close * (Decimal(1) + daily_limit)).quantize(Decimal("0.01"))

    def limit_down(self, daily_limit: Decimal) -> Decimal:
        """跌停价 = 前收盘 × (1 − 涨跌停幅度)。"""
        return (self.prev_close * (Decimal(1) - daily_limit)).quantize(Decimal("0.01"))
