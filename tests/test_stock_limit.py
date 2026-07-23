"""StockModel 涨跌停计算单测（纯逻辑）。"""

from decimal import Decimal

from src.models import Stock


def make_stock(prev_close=Decimal(10)):
    return Stock(id=1, code="000001", name="T", industry="X",
                 current_price=prev_close, init_price=prev_close,
                 mu=Decimal(0), sigma=Decimal(0), prev_close=prev_close)


def test_limit_up_10pct():
    s = make_stock(Decimal(10))
    assert s.limit_up(Decimal("0.10")) == Decimal("11.00")


def test_limit_down_10pct():
    s = make_stock(Decimal(10))
    assert s.limit_down(Decimal("0.10")) == Decimal("9.00")


def test_limit_rounding_to_cent():
    # 13.37 × 1.10 = 14.707 → 14.71
    s = make_stock(Decimal("13.37"))
    assert s.limit_up(Decimal("0.10")) == Decimal("14.71")
