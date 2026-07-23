"""费用计算：佣金 + 印花税。纯函数，便于单测。"""

from decimal import Decimal, ROUND_UP

import src.dao as dao
from src.config.settings import app_config


class FeeCalculator:
    @staticmethod
    def commission(amount: Decimal) -> Decimal:
        """佣金：成交金额 × 佣金率，最低 5 元。买/卖双向收取。"""
        rate = app_config.commission_rate
        minimum = app_config.commission_min
        fee = (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_UP)
        return fee if fee > minimum else minimum

    @staticmethod
    def stamp_duty(amount: Decimal, is_sell: bool) -> Decimal:
        """印花税：仅卖出单边按成交金额 × 印花税率收取。"""
        if not is_sell:
            return Decimal(0)
        return (amount * app_config.stamp_duty).quantize(Decimal("0.01"), rounding=ROUND_UP)

    @staticmethod
    def total(amount: Decimal, is_sell: bool) -> Decimal:
        return FeeCalculator.commission(amount) + FeeCalculator.stamp_duty(amount, is_sell)
