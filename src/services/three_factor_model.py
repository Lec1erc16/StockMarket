"""Deterministic market/industry/stock three-factor price model."""

import hashlib
from datetime import date
from decimal import Decimal, localcontext

from src.models import LimitState, Stock
from src.utils.decimal_utils import round_money


class ThreeFactorPriceModel:
    """Generate reproducible correlated intraday prices using Decimal math."""

    def __init__(
        self,
        *,
        base_seed: int,
        algorithm_version: str = "v1",
        market_weight: Decimal = Decimal("0.50"),
        industry_weight: Decimal = Decimal("0.25"),
        stock_weight: Decimal = Decimal("0.25"),
        trading_days_per_year: int = 252,
        ticks_per_day: int = 10,
        daily_limit: Decimal = Decimal("0.10"),
    ) -> None:
        total_weight = market_weight + industry_weight + stock_weight
        if total_weight != Decimal(1):
            raise ValueError("三因子方差权重之和必须为 1")
        if trading_days_per_year <= 0 or ticks_per_day <= 0:
            raise ValueError("交易日数和每日 tick 数必须为正整数")
        self.base_seed = base_seed
        self.algorithm_version = algorithm_version
        self.market_weight = market_weight
        self.industry_weight = industry_weight
        self.stock_weight = stock_weight
        self.dt = Decimal(1) / Decimal(trading_days_per_year * ticks_per_day)
        self.daily_limit = daily_limit

    def next_price(
        self,
        stock: Stock,
        trade_date: date,
        tick_no: int,
        previous_price: Decimal,
        previous_limit_state: LimitState = LimitState.NONE,
    ) -> tuple[Decimal, LimitState]:
        if previous_limit_state is LimitState.UP:
            return stock.limit_up(self.daily_limit), LimitState.UP
        if previous_limit_state is LimitState.DOWN:
            return stock.limit_down(self.daily_limit), LimitState.DOWN

        market_z = self.normal(trade_date, tick_no, "MARKET", "ALL")
        industry_z = self.normal(
            trade_date, tick_no, "INDUSTRY", stock.industry or "UNKNOWN"
        )
        stock_z = self.normal(trade_date, tick_no, "STOCK", stock.code)

        with localcontext() as ctx:
            ctx.prec = 34
            sigma = stock.sigma
            variance_scale = (
                self.market_weight * stock.market_beta ** 2
                + self.industry_weight * stock.industry_beta ** 2
                + self.stock_weight
            )
            effective_variance = sigma ** 2 * variance_scale
            sqrt_dt = self.dt.sqrt()
            shock = sigma * sqrt_dt * (
                self.market_weight.sqrt() * stock.market_beta * market_z
                + self.industry_weight.sqrt() * stock.industry_beta * industry_z
                + self.stock_weight.sqrt() * stock_z
            )
            exponent = (stock.mu - Decimal("0.5") * effective_variance) * self.dt + shock
            raw_price = previous_price * exponent.exp()

        limit_up = stock.limit_up(self.daily_limit)
        limit_down = stock.limit_down(self.daily_limit)
        rounded_price = round_money(raw_price)
        if rounded_price >= limit_up:
            return limit_up, LimitState.UP
        if rounded_price <= limit_down:
            return limit_down, LimitState.DOWN
        return rounded_price, LimitState.NONE

    def normal(self, trade_date: date, tick_no: int, scope: str, key: str) -> Decimal:
        """Approximate N(0,1) deterministically with twelve uniform samples."""
        values = (
            self._uniform(trade_date, tick_no, scope, key, sample_no)
            for sample_no in range(12)
        )
        return sum(values, Decimal(0)) - Decimal(6)

    def _uniform(
        self,
        trade_date: date,
        tick_no: int,
        scope: str,
        key: str,
        sample_no: int,
    ) -> Decimal:
        coordinate = "|".join(
            (
                str(self.base_seed),
                self.algorithm_version,
                trade_date.isoformat(),
                str(tick_no),
                scope,
                key,
                str(sample_no),
            )
        )
        value = int.from_bytes(hashlib.sha256(coordinate.encode("utf-8")).digest(), "big")
        return Decimal(value) / Decimal(1 << 256)
