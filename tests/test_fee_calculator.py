"""FeeCalculator 单元测试：佣金/印花税/最低 5 元。"""

from decimal import Decimal

from src.services import FeeCalculator


def test_commission_min_5():
    # 成交金额 10000 × 0.03% = 3 元 < 5 元，取最低 5 元
    assert FeeCalculator.commission(Decimal(10000)) == Decimal(5)


def test_commission_above_min():
    # 50000 × 0.03% = 15 元
    assert FeeCalculator.commission(Decimal(50000)) == Decimal(15)


def test_stamp_duty_only_on_sell():
    assert FeeCalculator.stamp_duty(Decimal(10000), is_sell=False) == Decimal(0)
    # 10000 × 0.05% = 5 元
    assert FeeCalculator.stamp_duty(Decimal(10000), is_sell=True) == Decimal(5)


def test_total_buy():
    # 买入：佣金 5（最低）+ 印花税 0
    assert FeeCalculator.total(Decimal(10000), is_sell=False) == Decimal(5)


def test_total_sell():
    # 卖出：佣金 15 + 印花税 25
    assert FeeCalculator.total(Decimal(50000), is_sell=True) == Decimal(40)
