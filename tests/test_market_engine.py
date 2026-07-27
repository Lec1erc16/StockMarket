"""MarketEngine._gbm_next 单元测试：GBM 公式与确定性种子。"""

from datetime import date
from decimal import Decimal

from src.services import MarketEngine


def test_gbm_zero_volatility_constant_price():
    """sigma=0 时无随机项，价格按漂移率指数增长。"""
    engine = MarketEngine(seed=42)
    price = Decimal(100)
    mu = Decimal(0)
    sigma = Decimal(0)
    # sigma=0: S(t+dt) = S(t)*exp(mu*dt)
    nxt = engine._gbm_next(price, mu, sigma, dt=Decimal(1))
    assert abs(float(nxt) - 100.0) < 1e-6


def test_gbm_reproducible_with_seed():
    a = MarketEngine(seed=7)
    b = MarketEngine(seed=7)
    p1 = a._gbm_next(Decimal(100), Decimal(0.1), Decimal(0.2))
    p2 = b._gbm_next(Decimal(100), Decimal(0.1), Decimal(0.2))
    assert p1 == p2


def test_gbm_positive_price():
    engine = MarketEngine(seed=1)
    p = engine._gbm_next(Decimal(50), Decimal(-0.5), Decimal(0.8))
    assert p > 0


def test_explicit_start_date_is_preserved():
    engine = MarketEngine(start_date=date(2026, 7, 20))
    assert engine._current_date == date(2026, 7, 20)


def test_next_trading_day_skips_weekend():
    friday = date(2026, 7, 24)
    assert MarketEngine._next_trading_day(friday) == date(2026, 7, 27)


def test_next_trading_day_advances_weekday():
    monday = date(2026, 7, 20)
    assert MarketEngine._next_trading_day(monday) == date(2026, 7, 21)


def test_next_trading_day_skips_full_weekend():
    saturday = date(2026, 7, 25)
    assert MarketEngine._next_trading_day(saturday) == date(2026, 7, 27)
