"""Market state and tick DTO/DAO mapping tests."""

from datetime import date, datetime
from decimal import Decimal

from src.dao.market_state_dao import MarketStateDao
from src.dao.quote_tick_dao import QuoteTickDao
from src.models import LimitState, MarketPhase, MarketRunMode


def test_market_state_mapping_uses_enums():
    state = MarketStateDao._to_entity({
        "id": 1,
        "trade_date": date(2026, 7, 20),
        "phase": "TRADING",
        "run_mode": "PAUSED",
        "current_tick": 4,
        "base_seed": 42,
        "algorithm_version": "v1",
        "generation": 2,
        "remaining_wait_ms": 1000,
        "next_action_at": None,
        "version": 8,
        "updated_at": datetime(2026, 7, 20),
    })
    assert state.phase is MarketPhase.TRADING
    assert state.run_mode is MarketRunMode.PAUSED
    assert state.trade_date == date(2026, 7, 20)


def test_quote_tick_mapping_uses_decimal_and_limit_state():
    tick = QuoteTickDao._to_entity({
        "id": 3,
        "stock_id": 1,
        "trade_date": date(2026, 7, 20),
        "tick_no": 2,
        "price": Decimal("10.25"),
        "limit_state": "UP",
        "occurred_at": datetime(2026, 7, 20),
    })
    assert tick.price == Decimal("10.25")
    assert tick.limit_state is LimitState.UP
