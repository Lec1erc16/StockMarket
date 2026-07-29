"""股票实体。"""

from dataclasses import dataclass
from decimal import Decimal
from datetime import date, datetime

from src.utils.decimal_utils import round_money


@dataclass
class Stock:
    id: int
    code: str
    name: str
    industry: str | None
    current_price: Decimal
    init_price: Decimal
    mu: Decimal          # 漂移率
    sigma: Decimal       # 波动率
    prev_close: Decimal  # 前收盘价（涨跌停基准）
    updated_at: datetime | None = None
    market: str = "CN"
    market_beta: Decimal = Decimal(1)
    industry_beta: Decimal = Decimal(1)
    benchmark_date: date | None = None
    benchmark_open: Decimal = Decimal(0)
    benchmark_prev_close: Decimal = Decimal(0)

    def limit_up(self, daily_limit: Decimal) -> Decimal:
        """涨停价 = 前收盘 × (1 + 涨跌停幅度)。"""
        return round_money(self.prev_close * (Decimal(1) + daily_limit))

    def limit_down(self, daily_limit: Decimal) -> Decimal:
        """跌停价 = 前收盘 × (1 − 涨跌停幅度)。"""
        return round_money(self.prev_close * (Decimal(1) - daily_limit))
