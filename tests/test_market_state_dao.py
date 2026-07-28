"""MarketStateDao lock timeout tests."""

from src.dao.market_state_dao import MarketStateDao


def test_write_guard_default_timeout_is_below_connection_read_timeout():
    class FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            pass

        def execute(self, sql, params=None):
            if "GET_LOCK" in sql:
                self.timeout = params[1]

        def fetchone(self):
            return {"acquired": 0}

    class FakeConnection:
        def __init__(self):
            self.cursor_instance = FakeCursor()

        def cursor(self):
            return self.cursor_instance

    connection = FakeConnection()
    state_dao = MarketStateDao(connection)
    state_dao.lock_name = lambda purpose: "test:write"

    assert state_dao.acquire_market_write_guard() is False
    assert connection.cursor_instance.timeout == 5
