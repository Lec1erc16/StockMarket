"""Deterministic three-factor market model tests."""

from datetime import date
from decimal import Decimal

from src.models import LimitState, Stock
from src.services import ThreeFactorPriceModel


def make_stock(
    code: str = "600000",
    industry: str = "银行",
    sigma: Decimal = Decimal("0.20"),
    market_beta: Decimal = Decimal("1.00"),
    industry_beta: Decimal = Decimal("1.00"),
) -> Stock:
    return Stock(
        id=1,
        code=code,
        name=code,
        industry=industry,
        current_price=Decimal("100.00"),
        init_price=Decimal("100.00"),
        mu=Decimal("0.08"),
        sigma=sigma,
        prev_close=Decimal("100.00"),
        market_beta=market_beta,
        industry_beta=industry_beta,
    )


def test_three_factor_price_is_reproducible():
    stock = make_stock()
    a = ThreeFactorPriceModel(base_seed=42)
    b = ThreeFactorPriceModel(base_seed=42)
    assert a.next_price(stock, date(2026, 7, 20), 1, Decimal("100")) == (
        b.next_price(stock, date(2026, 7, 20), 1, Decimal("100"))
    )


def test_factor_coordinates_do_not_depend_on_call_order():
    model = ThreeFactorPriceModel(base_seed=7)
    trade_date = date(2026, 7, 20)
    first_a = model.next_price(make_stock("A"), trade_date, 2, Decimal("100"))
    model.next_price(make_stock("B"), trade_date, 2, Decimal("100"))
    second_a = model.next_price(make_stock("A"), trade_date, 2, Decimal("100"))
    assert first_a == second_a


def test_same_industry_uses_same_industry_factor():
    model = ThreeFactorPriceModel(base_seed=9)
    trade_date = date(2026, 7, 20)
    assert model.normal(trade_date, 3, "INDUSTRY", "银行") == model.normal(
        trade_date, 3, "INDUSTRY", "银行"
    )
    assert model.normal(trade_date, 3, "INDUSTRY", "银行") != model.normal(
        trade_date, 3, "INDUSTRY", "医药"
    )


def test_limit_state_stays_locked():
    model = ThreeFactorPriceModel(base_seed=1)
    stock = make_stock()
    assert model.next_price(
        stock,
        date(2026, 7, 20),
        5,
        Decimal("110.00"),
        LimitState.UP,
    ) == (Decimal("110.00"), LimitState.UP)


def test_generated_price_is_rounded_to_cent():
    model = ThreeFactorPriceModel(base_seed=11)
    price, _ = model.next_price(
        make_stock(), date(2026, 7, 20), 1, Decimal("100")
    )
    assert price == price.quantize(Decimal("0.01"))


def test_rounded_limit_price_becomes_locked(monkeypatch):
    model = ThreeFactorPriceModel(base_seed=1)
    stock = make_stock(sigma=Decimal(0))
    stock.mu = Decimal("238.257")
    price, state = model.next_price(
        stock, date(2026, 7, 20), 1, Decimal("109.99")
    )
    assert price == Decimal("110.00")
    assert state is LimitState.UP


def test_market_factor_beta_changes_generated_price():
    model = ThreeFactorPriceModel(base_seed=17)
    trade_date = date(2026, 7, 20)
    low_beta = make_stock("A", market_beta=Decimal("0"))
    high_beta = make_stock("A", market_beta=Decimal("2"))
    assert model.next_price(low_beta, trade_date, 4, Decimal("100")) != (
        model.next_price(high_beta, trade_date, 4, Decimal("100"))
    )


def test_industry_factor_changes_generated_price():
    model = ThreeFactorPriceModel(base_seed=19)
    trade_date = date(2026, 7, 20)
    bank = make_stock("A", industry="银行")
    medicine = make_stock("A", industry="医药")
    assert model.next_price(bank, trade_date, 6, Decimal("100")) != (
        model.next_price(medicine, trade_date, 6, Decimal("100"))
    )


def test_stock_factor_changes_generated_price_by_code():
    model = ThreeFactorPriceModel(base_seed=23)
    trade_date = date(2026, 7, 20)
    assert model.next_price(make_stock("A"), trade_date, 7, Decimal("100")) != (
        model.next_price(make_stock("B"), trade_date, 7, Decimal("100"))
    )


def test_real_three_factor_path_stays_positive():
    model = ThreeFactorPriceModel(base_seed=29)
    stock = make_stock(sigma=Decimal("0.80"))
    price = Decimal("100")
    limit_state = LimitState.NONE
    for tick_no in range(1, 11):
        price, limit_state = model.next_price(
            stock,
            date(2026, 7, 20),
            tick_no,
            price,
            limit_state,
        )
        assert price > 0
        assert price == price.quantize(Decimal("0.01"))
