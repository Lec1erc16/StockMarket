"""MySQL integration tests for market transactions and recovery.

Set STOCKMARKET_TEST_DB_NAME to an isolated database name containing "test".
The configured database is dropped and recreated for every test.
"""

import os
import re
import threading
import time
from pathlib import Path

import pymysql
import pytest

from src.config.settings import AppConfig, db_config
from src.dao import MarketStateDao, QuoteTickDao
from src.models import MarketPhase, MarketRunMode, OrderDirection
from src.services import MarketEngine, TradeCommand, TradeService
from src.services.market_engine import MarketStateError


pytestmark = pytest.mark.mysql


def _test_database_name() -> str:
    name = os.getenv("STOCKMARKET_TEST_DB_NAME", "")
    if not name:
        pytest.skip("未配置 STOCKMARKET_TEST_DB_NAME")
    if not re.fullmatch(r"stockmarket_test_[A-Za-z0-9_]+", name, re.IGNORECASE):
        pytest.fail("MySQL 集成测试库名必须匹配 stockmarket_test_<suffix>")
    if name.casefold() == db_config.database.casefold():
        pytest.fail("MySQL 集成测试库不能与应用数据库同名")
    return name


def _server_connection(database: str | None = None):
    return pymysql.connect(
        host=db_config.host,
        port=db_config.port,
        user=db_config.user,
        password=db_config.password,
        database=database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


def _schema_statements(database: str) -> list[str]:
    schema_path = Path(__file__).resolve().parents[2] / "docs" / "数据库设计.sql"
    text = schema_path.read_text(encoding="utf-8")
    text = text.replace("stockmarket", database)
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("--")]
    return [statement.strip() for statement in "\n".join(lines).split(";") if statement.strip()]


@pytest.fixture()
def mysql_market():
    database = _test_database_name()
    server = _server_connection()
    try:
        with server.cursor() as cursor:
            for statement in _schema_statements(database):
                cursor.execute(statement)
        server.commit()
    finally:
        server.close()

    def connection_factory():
        return _server_connection(database)

    yield connection_factory

    server = _server_connection()
    try:
        with server.cursor() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS `{database}`")
        server.commit()
    finally:
        server.close()


def _advance_to_closing(engine: MarketEngine):
    state = engine._open_day()
    assert state.phase is MarketPhase.TRADING
    for _ in range(10):
        state = engine._advance_tick()
    assert state.phase is MarketPhase.CLOSING
    return state


def test_full_market_day_commits_complete_ticks_and_closes(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    _advance_to_closing(engine)
    closed = engine._finish_close()

    assert closed.phase is MarketPhase.CLOSED
    conn = mysql_market()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS count FROM stocks")
            stock_count = cursor.fetchone()["count"]
            cursor.execute("SELECT COUNT(*) AS count FROM quote_ticks")
            assert cursor.fetchone()["count"] == stock_count * 11
            cursor.execute(
                "SELECT COUNT(*) AS count FROM quotes "
                "WHERE status='CLOSED' AND tick_count=10"
            )
            assert cursor.fetchone()["count"] == stock_count
    finally:
        conn.close()


def test_close_handler_failure_rolls_back_and_keeps_closing(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    _advance_to_closing(engine)

    def failing_handler(_, *, conn, stop_event):
        with conn.cursor() as cursor:
            cursor.execute(
                "UPDATE system_config SET value='999' WHERE `key`='market_tick_seconds'"
            )
        raise RuntimeError("injected close failure")

    engine.on_close(failing_handler)
    with pytest.raises(RuntimeError, match="injected close failure"):
        engine._finish_close()

    conn = mysql_market()
    try:
        assert MarketStateDao(conn).get().phase is MarketPhase.CLOSING
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT value FROM system_config WHERE `key`='market_tick_seconds'"
            )
            assert cursor.fetchone()["value"] == "30"
            cursor.execute("SELECT COUNT(*) AS count FROM quotes WHERE status='CLOSED'")
            assert cursor.fetchone()["count"] == 0
    finally:
        conn.close()


def test_trading_recovery_replays_identical_deterministic_tick(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    engine._open_day()
    first = engine._advance_tick()
    conn = mysql_market()
    try:
        original = {
            tick.stock_id: tick.price
            for tick in QuoteTickDao(conn).find_market_tick(first.trade_date, 1)
        }
    finally:
        conn.close()

    recovered = engine.recover()
    assert recovered.phase is MarketPhase.PRE_OPEN
    assert recovered.generation == 2
    engine._open_day()
    replayed = engine._advance_tick()
    conn = mysql_market()
    try:
        replay = {
            tick.stock_id: tick.price
            for tick in QuoteTickDao(conn).find_market_tick(replayed.trade_date, 1)
        }
    finally:
        conn.close()
    assert replay == original


def test_only_one_engine_can_hold_mysql_leader_lock(mysql_market):
    first = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    second = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    try:
        first._acquire_leader_lock()
        assert first.is_leader is True
        with pytest.raises(Exception, match="另一个进程"):
            second._acquire_leader_lock()
        first._release_leader_lock()
        second._acquire_leader_lock()
        assert second.is_leader is True
    finally:
        first._release_leader_lock()
        second._release_leader_lock()


def test_trade_is_rejected_without_ready_market_worker(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    engine._open_day()
    conn = mysql_market()
    try:
        result = TradeService(conn).execute_trade(
            999999,
            TradeCommand(
                direction=OrderDirection.BUY,
                stock_id=1,
                qty=100,
            ),
        )
        assert result.success is False
        assert result.errors == ["行情服务不可用，暂不能交易"]
    finally:
        conn.rollback()
        conn.close()


def test_scheduler_failure_persists_paused_market(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    engine._open_day()
    engine._disable_trading_after_failure()
    conn = mysql_market()
    try:
        state = MarketStateDao(conn).get()
        assert state.phase is MarketPhase.TRADING
        assert state.run_mode is MarketRunMode.PAUSED
        assert state.next_action_at is None
        assert state.remaining_wait_ms is not None
    finally:
        conn.close()


def test_corrupt_ohlc_is_rejected_before_close(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    state = _advance_to_closing(engine)
    conn = mysql_market()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "UPDATE quotes SET high=high+1 WHERE trade_date=%s AND stock_id=1",
                (state.trade_date,),
            )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(MarketStateError, match="OHLC"):
        engine._finish_close()


def test_start_resumes_paused_worker_without_lost_wakeup(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    try:
        assert engine.start_scheduler() is True
        paused = engine.pause()
        assert paused.run_mode is MarketRunMode.PAUSED
        resumed = engine.start()
        assert resumed.run_mode is MarketRunMode.RUNNING
        assert engine.scheduler_alive is True
        assert engine.scheduler_error is None
    finally:
        engine.stop()


def test_real_worker_lock_failure_removes_ready_and_pauses(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    try:
        assert engine.start_scheduler() is True
        engine._has_leader_lock = lambda: False
        engine._wake.set()
        deadline = time.monotonic() + 5
        while engine.scheduler_alive and time.monotonic() < deadline:
            time.sleep(0.01)
        assert engine.scheduler_alive is False
        assert "MarketLeaderUnavailable" in (engine.scheduler_error or "")
        conn = mysql_market()
        try:
            leader_owner, ready_owner = MarketStateDao(conn).market_authority_owners()
            state = MarketStateDao(conn).get()
            assert leader_owner is None
            assert ready_owner is None
            assert state.run_mode is MarketRunMode.PAUSED
        finally:
            conn.close()
    finally:
        engine.stop()


def test_market_write_guard_serializes_connections(mysql_market):
    first = mysql_market()
    second = mysql_market()
    try:
        first_dao = MarketStateDao(first)
        second_dao = MarketStateDao(second)
        assert first_dao.acquire_market_write_guard(timeout_seconds=0) is True
        assert second_dao.acquire_market_write_guard(timeout_seconds=0) is False
        first_dao.release_market_write_guard()
        assert second_dao.acquire_market_write_guard(timeout_seconds=0) is True
        second_dao.release_market_write_guard()
    finally:
        first.close()
        second.close()


def test_pre_open_rejects_partial_closed_market_day(mysql_market):
    conn = mysql_market()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO quotes(stock_id, trade_date, open, high, low, close, "
                "volume, tick_count, status, closed_at) "
                "VALUES(1, '2026-07-20', 10, 10, 10, 10, 0, 10, 'CLOSED', NOW(6))"
            )
        conn.commit()
    finally:
        conn.close()

    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    with pytest.raises(MarketStateError):
        engine.recover()

    conn = mysql_market()
    try:
        state = MarketStateDao(conn).get()
        assert state.trade_date.isoformat() == "2026-07-20"
        assert state.phase is MarketPhase.PRE_OPEN
    finally:
        conn.close()


def test_pre_open_rejects_partial_previous_market_day(mysql_market):
    conn = mysql_market()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "UPDATE market_state SET trade_date='2026-07-21', phase='PRE_OPEN', "
                "run_mode='RUNNING', current_tick=0, remaining_wait_ms=NULL, "
                "next_action_at=NULL WHERE id=1"
            )
            cursor.execute(
                "INSERT INTO quotes(stock_id, trade_date, open, high, low, close, "
                "volume, tick_count, status, closed_at) "
                "VALUES(1, '2026-07-20', 10, 10, 10, 10, 0, 10, 'CLOSED', NOW(6))"
            )
        conn.commit()
    finally:
        conn.close()

    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    with pytest.raises(MarketStateError):
        engine.recover()

    conn = mysql_market()
    try:
        state = MarketStateDao(conn).get()
        assert state.trade_date.isoformat() == "2026-07-21"
        assert state.phase is MarketPhase.PRE_OPEN
    finally:
        conn.close()


def test_scheduler_start_does_not_wait_for_blocked_recovery():
    connection_started = threading.Event()
    release_connection = threading.Event()

    def blocked_connection_factory():
        connection_started.set()
        release_connection.wait(5)
        raise RuntimeError("cancelled blocked connection")

    engine = MarketEngine(
        connection_factory=blocked_connection_factory,
        config=AppConfig(),
    )
    started_at = time.monotonic()
    assert engine.start_scheduler() is True
    assert time.monotonic() - started_at < 1
    assert connection_started.wait(1)
    timer = threading.Timer(0.2, release_connection.set)
    timer.start()
    engine.stop()
    timer.cancel()
    assert engine.scheduler_alive is False


def test_named_locks_are_isolated_by_database(mysql_market):
    primary = mysql_market()
    sibling_name = f"{_test_database_name()}_sibling"
    server = _server_connection()
    sibling = None
    try:
        with server.cursor() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS `{sibling_name}`")
            cursor.execute(
                f"CREATE DATABASE `{sibling_name}` "
                "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        server.commit()
        sibling = _server_connection(sibling_name)
        primary_dao = MarketStateDao(primary)
        sibling_dao = MarketStateDao(sibling)
        for purpose in ("engine", "ready", "write"):
            primary_lock = primary_dao.lock_name(purpose)
            sibling_lock = sibling_dao.lock_name(purpose)
            assert primary_lock != sibling_lock
            with primary.cursor() as cursor:
                cursor.execute(
                    "SELECT GET_LOCK(%s, 0) AS acquired",
                    (primary_lock,),
                )
                assert cursor.fetchone()["acquired"] == 1
            with sibling.cursor() as cursor:
                cursor.execute(
                    "SELECT GET_LOCK(%s, 0) AS acquired",
                    (sibling_lock,),
                )
                assert cursor.fetchone()["acquired"] == 1
    finally:
        primary.close()
        if sibling is not None:
            sibling.close()
        with server.cursor() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS `{sibling_name}`")
        server.commit()
        server.close()


def test_public_stop_interrupts_worker_blocked_on_row_lock(mysql_market):
    blocker = mysql_market()
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    try:
        MarketStateDao(blocker).get(for_update=True)
        assert engine.start_scheduler() is True
        deadline = time.monotonic() + 2
        while not engine.is_leader and time.monotonic() < deadline:
            time.sleep(0.01)
        assert engine.is_leader is True

        started_at = time.monotonic()
        engine.stop()
        assert time.monotonic() - started_at < 5
        assert engine.scheduler_alive is False
        assert engine._active_connections == set()
    finally:
        blocker.rollback()
        blocker.close()
        if engine.scheduler_alive:
            engine.stop()

    conn = mysql_market()
    try:
        assert MarketStateDao(conn).market_authority_owners() == (None, None)
    finally:
        conn.close()


def test_public_stop_interrupts_control_transaction_after_ready(mysql_market):
    engine = MarketEngine(connection_factory=mysql_market, config=AppConfig())
    blocker = mysql_market()
    control_thread = None
    try:
        assert engine.start_scheduler() is True
        deadline = time.monotonic() + 5
        while not engine.is_leader and time.monotonic() < deadline:
            time.sleep(0.01)
        while time.monotonic() < deadline:
            conn = mysql_market()
            try:
                leader, ready = MarketStateDao(conn).market_authority_owners()
            finally:
                conn.close()
            if leader is not None and ready == leader:
                break
            time.sleep(0.01)
        else:
            pytest.fail("scheduler did not become ready")

        engine.pause()
        MarketStateDao(blocker).get(for_update=True)
        errors = []

        def control():
            try:
                engine.next_tick()
            except Exception as exc:
                errors.append(exc)

        control_thread = threading.Thread(target=control)
        control_thread.start()
        time.sleep(0.1)
        started_at = time.monotonic()
        engine.stop()
        assert time.monotonic() - started_at < 5
        assert engine._active_connections == set()
        control_thread.join(timeout=2)
        assert control_thread.is_alive() is False
        assert errors
    finally:
        blocker.rollback()
        blocker.close()
        if control_thread and control_thread.is_alive():
            control_thread.join(timeout=1)
        if engine.scheduler_alive:
            engine.stop()

    conn = mysql_market()
    try:
        dao = MarketStateDao(conn)
        assert dao.market_authority_owners() == (None, None)
        assert dao.acquire_market_write_guard(timeout_seconds=0) is True
        dao.release_market_write_guard()
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS count FROM information_schema.innodb_trx trx "
                "JOIN information_schema.processlist p ON p.id=trx.trx_mysql_thread_id "
                "WHERE p.db=DATABASE()"
            )
            assert cursor.fetchone()["count"] == 0
    finally:
        conn.close()
