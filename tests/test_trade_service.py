"""TradeService transaction finalization tests."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from src.api.routers import trade as trade_router
from src.api.schemas.trade import OrderIn
from src.models import (
    MarketPhase,
    MarketRunMode,
    OrderDirection,
    PositionType,
)
from src.services.trade_service import TradeCommand, TradeService


def test_release_failure_after_commit_does_not_hide_success(monkeypatch):
    class FakeConnection:
        def __init__(self):
            self.committed = False

        def commit(self):
            self.committed = True

        def rollback(self):
            raise AssertionError("committed transaction must not be rolled back")

    class FakeStateDao:
        def __init__(self, conn):
            self.conn = conn

        def acquire_market_write_guard(self):
            return True

        def get(self, for_update=False):
            return SimpleNamespace(
                phase=MarketPhase.TRADING,
                run_mode=MarketRunMode.RUNNING,
                trade_date=date(2026, 7, 20),
                current_tick=3,
            )

        def market_authority_owners(self):
            return (42, 42)

        def release_market_write_guard(self):
            raise RuntimeError("connection lost after commit")

    class FakeUserDao:
        def __init__(self, conn):
            pass

        def find_by_id(self, user_id):
            return SimpleNamespace(cash=Decimal("100000"))

        def update_cash(self, user_id, cash):
            pass

    class FakeStockDao:
        def __init__(self, conn):
            pass

        def find_by_id(self, stock_id):
            return SimpleNamespace(current_price=Decimal("10.00"))

    class FakePositionDao:
        def __init__(self, conn):
            pass

        def find(self, user_id, stock_id, position_type):
            assert position_type is PositionType.LONG
            return None

        def upsert(self, position):
            pass

    class FakeOrderDao:
        def __init__(self, conn):
            pass

        def create(self, order):
            return 123

    class FakeTradeLogDao:
        def __init__(self, conn):
            pass

        def insert(self, trade_log):
            pass

    class FakeAssetCalculator:
        def __init__(self, conn):
            pass

        def total_assets(self, user_id):
            return Decimal("99995")

    monkeypatch.setattr("src.services.trade_service.dao.MarketStateDao", FakeStateDao)
    monkeypatch.setattr("src.services.trade_service.dao.UserDao", FakeUserDao)
    monkeypatch.setattr("src.services.trade_service.dao.StockDao", FakeStockDao)
    monkeypatch.setattr("src.services.trade_service.dao.PositionDao", FakePositionDao)
    monkeypatch.setattr("src.services.trade_service.dao.OrderDao", FakeOrderDao)
    monkeypatch.setattr("src.services.trade_service.dao.TradeLogDao", FakeTradeLogDao)
    monkeypatch.setattr(
        "src.services.trade_service.AssetCalculator", FakeAssetCalculator
    )

    connection = FakeConnection()
    service = TradeService(connection)
    monkeypatch.setattr(service, "validate", lambda user_id, cmd: [])

    result = service.execute_trade(
        7,
        TradeCommand(direction=OrderDirection.BUY, stock_id=1, qty=100),
    )

    assert connection.committed is True
    assert result.success is True
    assert result.order_id == 123
    assert result.total_assets == Decimal("99995")


def test_order_route_uses_assets_from_committed_trade(monkeypatch):
    class FakeTradeService:
        def __init__(self, conn):
            pass

        def execute_trade(self, user_id, command):
            return SimpleNamespace(
                success=True,
                order_id=123,
                net_amount=Decimal("-1005"),
                fee=Decimal("5"),
                total_assets=Decimal("99995"),
                errors=[],
            )

    class InvalidConnection:
        def cursor(self):
            raise AssertionError("route must not query after trade commit")

    monkeypatch.setattr(trade_router, "TradeService", FakeTradeService)

    response = trade_router.create_order(
        OrderIn(stock_id=1, direction="BUY", qty=100),
        user=SimpleNamespace(id=7),
        conn=InvalidConnection(),
    )

    assert response["data"]["total_assets"] == Decimal("99995")
