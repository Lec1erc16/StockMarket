"""MarketEngine._gbm_next 单元测试：GBM 公式与确定性种子。"""

from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
import threading

import pytest

from src.config.settings import AppConfig
from src.models import MarketPhase, MarketRunMode, MarketState
from src.services import MarketEngine
from src.services.market_engine import _ControlCommand, MarketStateError


class FakeClock:
    def __init__(self) -> None:
        self.wall = datetime(2026, 7, 20, 9, 0, 0)
        self.monotonic = 1_000_000_000

    def wall_now(self) -> datetime:
        return self.wall

    def monotonic_ns(self) -> int:
        return self.monotonic


class FakeWake:
    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.timeout = None

    def wait(self, timeout=None):
        self.timeout = timeout
        if timeout is not None:
            self.clock.monotonic += int(timeout * 1_000_000_000)
        return False

    def clear(self):
        return None


def make_state(**changes) -> MarketState:
    state = MarketState(
        id=1,
        trade_date=date(2026, 7, 20),
        phase=MarketPhase.TRADING,
        run_mode=MarketRunMode.RUNNING,
        current_tick=3,
        base_seed=20260720,
        algorithm_version="v1",
        generation=1,
        remaining_wait_ms=None,
        next_action_at=datetime(2026, 7, 20, 9, 0, 30),
        version=4,
    )
    return replace(state, **changes)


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


def test_previous_trading_day_skips_weekend():
    monday = date(2026, 7, 27)
    assert MarketEngine._previous_trading_day(monday) == date(2026, 7, 24)


@pytest.mark.parametrize(
    ("phase", "tick"),
    [
        (MarketPhase.PRE_OPEN, 0),
        (MarketPhase.TRADING, 0),
        (MarketPhase.TRADING, 9),
        (MarketPhase.CLOSING, 10),
        (MarketPhase.CLOSED, 10),
    ],
)
def test_market_state_accepts_valid_phase_tick_combinations(phase, tick):
    engine = MarketEngine(config=AppConfig())
    next_action = (
        datetime(2026, 7, 20, 9, 0, 30)
        if phase in (MarketPhase.TRADING, MarketPhase.CLOSED)
        else None
    )
    engine._validate_state(
        make_state(phase=phase, current_tick=tick, next_action_at=next_action)
    )


@pytest.mark.parametrize(
    ("phase", "tick"),
    [
        (MarketPhase.PRE_OPEN, 1),
        (MarketPhase.TRADING, 10),
        (MarketPhase.CLOSING, 9),
        (MarketPhase.CLOSED, 9),
    ],
)
def test_market_state_rejects_invalid_phase_tick_combinations(phase, tick):
    engine = MarketEngine(config=AppConfig())
    with pytest.raises(MarketStateError, match="非法行情状态"):
        engine._validate_state(make_state(phase=phase, current_tick=tick))


def test_market_state_rejects_running_without_deadline():
    engine = MarketEngine(config=AppConfig())
    with pytest.raises(MarketStateError, match="缺少下一动作时间"):
        engine._validate_state(make_state(next_action_at=None))


def test_market_state_rejects_paused_deadline():
    engine = MarketEngine(config=AppConfig())
    with pytest.raises(MarketStateError, match="PAUSED"):
        engine._validate_state(make_state(run_mode=MarketRunMode.PAUSED))


def test_market_state_requires_paused_wait_for_active_session():
    engine = MarketEngine(config=AppConfig())
    with pytest.raises(MarketStateError, match="缺少剩余等待时间"):
        engine._validate_state(
            make_state(
                run_mode=MarketRunMode.PAUSED,
                next_action_at=None,
                remaining_wait_ms=None,
            )
        )


def test_pre_open_rejects_stale_paused_wait():
    engine = MarketEngine(config=AppConfig())
    with pytest.raises(MarketStateError, match="PRE_OPEN"):
        engine._validate_state(
            make_state(
                phase=MarketPhase.PRE_OPEN,
                current_tick=0,
                run_mode=MarketRunMode.PAUSED,
                next_action_at=None,
                remaining_wait_ms=1000,
            )
        )


def test_wait_uses_monotonic_deadline_after_wall_conversion():
    clock = FakeClock()
    engine = MarketEngine(config=AppConfig(), clock=clock)
    wake = FakeWake(clock)
    engine._wake = wake

    state = make_state(next_action_at=clock.wall + timedelta(seconds=30))
    assert engine._wait_until(state) == state.version
    assert wake.timeout == pytest.approx(30)
    assert clock.monotonic == 31_000_000_000


def test_pause_remaining_prefers_active_monotonic_deadline():
    clock = FakeClock()
    engine = MarketEngine(config=AppConfig(), clock=clock)
    state = make_state(next_action_at=clock.wall + timedelta(seconds=30))
    engine._wait_version = state.version
    engine._wait_deadline_ns = clock.monotonic + 18_500_000_000
    clock.wall += timedelta(hours=3)

    assert engine._remaining_wait_ms(state, clock.wall) == 18_500


def test_next_action_uses_injected_wall_clock():
    clock = FakeClock()
    engine = MarketEngine(config=AppConfig(), clock=clock)
    assert engine._next_action(MarketRunMode.RUNNING, 30) == (
        clock.wall + timedelta(seconds=30)
    )
    assert engine._next_action(MarketRunMode.PAUSED, 30) is None


def test_completed_wait_returns_the_waited_state_version():
    clock = FakeClock()
    engine = MarketEngine(config=AppConfig(), clock=clock)
    engine._wake = FakeWake(clock)
    state = make_state(version=8, next_action_at=clock.wall + timedelta(seconds=1))
    assert engine._wait_until(state) == 8


def test_concurrent_scheduler_start_creates_one_worker():
    class CountingEngine(MarketEngine):
        def __init__(self):
            super().__init__(config=AppConfig())
            self.worker_count = 0

        def _run_scheduler(self, started):
            self.worker_count += 1
            started.set()
            with self._leader_conn_lock:
                self._is_leader = True
            self._stop.wait(1)
            with self._leader_conn_lock:
                self._is_leader = False

    engine = CountingEngine()
    barrier = threading.Barrier(3)
    results = []

    def start():
        barrier.wait()
        results.append(engine.start_scheduler())

    threads = [threading.Thread(target=start) for _ in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join()

    assert results == [True, True]
    assert engine.worker_count == 1
    engine.stop()


def test_shutdown_rejects_failure_connection_created_after_snapshot():
    factory_entered = threading.Event()
    release_factory = threading.Event()

    class FakeConnection:
        def __init__(self):
            self.closed = False

        def _force_close(self):
            self.closed = True

    connection = FakeConnection()

    def connection_factory():
        factory_entered.set()
        release_factory.wait(1)
        return connection

    engine = MarketEngine(connection_factory=connection_factory, config=AppConfig())
    errors = []

    def open_failure_connection():
        try:
            engine._open_worker_connection(for_failure_pause=True)
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=open_failure_connection)
    thread.start()
    assert factory_entered.wait(1)
    engine._interrupt_active_connections()
    release_factory.set()
    thread.join(timeout=1)

    assert isinstance(errors[0], MarketStateError)
    assert connection.closed is True
    assert engine._active_connections == set()


def test_transaction_cleanup_preserves_error_and_unregisters_connection(monkeypatch):
    class FakeConnection:
        def rollback(self):
            raise RuntimeError("rollback failed")

        def close(self):
            raise RuntimeError("already closed")

    connection = FakeConnection()

    class FakeStateDao:
        def __init__(self, conn):
            self.conn = conn

        def acquire_market_write_guard(self):
            return True

        def get(self, for_update=False):
            raise ValueError("original database error")

        def release_market_write_guard(self):
            raise RuntimeError("release failed")

    monkeypatch.setattr("src.services.market_engine.dao.MarketStateDao", FakeStateDao)
    engine = MarketEngine(connection_factory=lambda: connection, config=AppConfig())

    with pytest.raises(ValueError, match="original database error"):
        engine.recover()

    assert engine._active_connections == set()


def test_scheduler_restart_discards_previous_generation_commands():
    class QueueInspectingEngine(MarketEngine):
        def __init__(self):
            super().__init__(config=AppConfig())
            self.initial_queue_size = None

        def _run_scheduler(self, started):
            self.initial_queue_size = self._commands.qsize()
            started.set()
            self._stop.wait(1)
            self._close_command_admission()

    engine = QueueInspectingEngine()
    stale = _ControlCommand(action="step", done=threading.Event())
    engine._commands.put(stale)

    assert engine.start_scheduler() is True
    assert engine.initial_queue_size == 0
    engine.stop()
    assert stale.done.is_set() is False
