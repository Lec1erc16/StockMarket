"""Persisted intraday market state machine."""

import logging
import queue
import random
import threading
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal

import src.dao as dao
from src.config.settings import app_config
from src.models import (
    LimitState,
    MarketPhase,
    MarketRunMode,
    MarketState,
    QuoteStatus,
    QuoteTick,
)
from src.utils.decimal_utils import round_money

from .three_factor_model import ThreeFactorPriceModel
from .market_clock import MarketClock, SystemMarketClock


class MarketStateError(RuntimeError):
    """Raised when a market control action conflicts with persisted state."""


class MarketLeaderUnavailable(RuntimeError):
    """Raised when another process owns the market scheduler lock."""


@dataclass
class MarketEvent:
    kind: str
    trade_date: date
    phase: MarketPhase
    run_mode: MarketRunMode
    tick_no: int
    version: int
    remaining_wait_ms: int | None
    stocks: list[dict]


@dataclass
class _ControlCommand:
    action: str
    done: threading.Event
    result: MarketState | None = None
    error: Exception | None = None


class MarketEngine:
    def __init__(
        self,
        event_callback=None,
        seed: int | None = None,
        start_date: date | None = None,
        *,
        connection_factory=None,
        config=None,
        clock: MarketClock | None = None,
    ) -> None:
        self.event_callback = event_callback
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._advance_lock = threading.RLock()
        self._lifecycle_lock = threading.Lock()
        self._current_date = start_date
        self._seed_override = seed
        self._rng = random.Random(seed)  # Compatibility for the legacy pure GBM API.
        self._on_close_handlers: list = []
        self._logger = logging.getLogger(__name__)
        self._leader_conn = None
        self._leader_connection_id: int | None = None
        self._is_leader = False
        self._leader_conn_lock = threading.RLock()
        self._connection_factory = connection_factory or dao.get_connection
        self._config = config or app_config
        self._clock = clock or SystemMarketClock()
        self._wait_deadline_ns: int | None = None
        self._wait_version: int | None = None
        self._scheduler_error: str | None = None
        self._commands: queue.Queue[_ControlCommand] = queue.Queue()
        self._commands_lock = threading.Lock()
        self._accepting_commands = False
        self._active_connections: set = set()
        self._active_connections_lock = threading.Lock()
        self._shutdown_requested = False

    def start(self) -> MarketState:
        """Start the scheduler and switch persisted run mode to RUNNING."""
        if not self.start_scheduler():
            raise MarketStateError("当前进程不是行情 leader，不能启动行情")
        return self._submit_control("resume")

    def start_scheduler(self) -> bool:
        """Start the worker without waiting for database recovery to finish."""
        started = threading.Event()
        with self._lifecycle_lock:
            if self._thread and self._thread.is_alive():
                self._wake.set()
                return True
            with self._active_connections_lock:
                self._shutdown_requested = False
            with self._commands_lock:
                self._commands = queue.Queue()
                self._accepting_commands = True
            self._stop.clear()
            self._scheduler_error = None
            self._thread = threading.Thread(
                target=self._run_scheduler,
                args=(started,),
                daemon=True,
            )
            self._thread.start()
        if not started.wait(timeout=1):
            self._stop.set()
            self._wake.set()
            thread = self._thread
            if thread and thread is not threading.current_thread():
                thread.join(timeout=1)
            if thread and thread.is_alive():
                raise RuntimeError("行情调度线程启动取消失败")
            raise RuntimeError("行情调度线程启动超时")
        self._wake.set()
        return True

    def _run_scheduler(self, started: threading.Event) -> None:
        """Own the leader connection and run recovery and scheduling in one thread."""
        started.set()
        try:
            self._raise_if_stopping()
            self._acquire_leader_lock()
            self._raise_if_stopping()
            recovered = self.recover()
            self._raise_if_stopping()
            self._acquire_ready_lock()
            self._raise_if_stopping()
            if recovered.phase is MarketPhase.CLOSING:
                self._finish_close()
            self._loop()
        except MarketLeaderUnavailable as exc:
            self._scheduler_error = f"{type(exc).__name__}: {exc}"
            self._logger.warning("当前进程以只读模式运行：%s", exc)
        except Exception as exc:
            self._scheduler_error = f"{type(exc).__name__}: {exc}"
            self._logger.exception("行情线程启动失败")
        finally:
            self._close_command_admission()
            self._release_leader_lock()

    def _raise_if_stopping(self) -> None:
        if self._stop.is_set():
            raise MarketStateError("行情调度启动已取消")

    def pause(self) -> MarketState:
        return self._submit_control("pause")

    def _pause(self) -> MarketState:
        state = self._set_run_mode(MarketRunMode.PAUSED)
        self._emit("market_paused", state)
        return state

    def resume(self) -> MarketState:
        return self._submit_control("resume")

    def _resume(self) -> MarketState:
        state = self._set_run_mode(MarketRunMode.RUNNING)
        self._emit("market_resumed", state)
        return state

    def stop(self) -> None:
        with self._lifecycle_lock:
            self._stop.set()
            self._wake.set()
            self._close_command_admission()
            self._interrupt_active_connections()
            if self._thread and self._thread is not threading.current_thread():
                self._thread.join(timeout=5)
            if self._thread and self._thread.is_alive():
                self._logger.error(
                    "行情线程未在中断连接后退出"
                )
                raise RuntimeError("行情线程未在超时内退出")
            self._release_leader_lock()

    def _open_worker_connection(self, *, for_failure_pause: bool = False):
        with self._active_connections_lock:
            if self._shutdown_requested or (
                self._stop.is_set() and not for_failure_pause
            ):
                raise MarketStateError("行情调度正在停止，拒绝创建数据库连接")
        conn = self._connection_factory()
        with self._active_connections_lock:
            if self._shutdown_requested or (
                self._stop.is_set() and not for_failure_pause
            ):
                self._abort_worker_connection(conn)
                raise MarketStateError("行情调度已取消数据库连接")
            self._active_connections.add(conn)
        return conn

    def _close_worker_connection(self, conn) -> None:
        with self._active_connections_lock:
            self._active_connections.discard(conn)
        try:
            conn.close()
        except Exception:
            pass

    @staticmethod
    def _abort_worker_connection(conn) -> None:
        try:
            force_close = getattr(conn, "_force_close", None)
            if force_close is not None:
                force_close()
            else:
                conn.close()
        except Exception:
            pass

    def _interrupt_active_connections(self) -> None:
        with self._active_connections_lock:
            self._shutdown_requested = True
            connections = list(self._active_connections)
        for conn in connections:
            self._abort_worker_connection(conn)

    def _rollback_best_effort(self, conn) -> None:
        try:
            conn.rollback()
        except Exception:
            self._logger.debug("回滚行情事务失败，连接可能已关闭", exc_info=True)

    def _release_write_guard_best_effort(self, state_dao) -> None:
        try:
            state_dao.release_market_write_guard()
        except Exception:
            self._logger.debug(
                "释放行情写入栅栏失败，连接关闭后由 MySQL 回收",
                exc_info=True,
            )

    @property
    def is_leader(self) -> bool:
        with self._leader_conn_lock:
            return self._is_leader

    @property
    def scheduler_alive(self) -> bool:
        """Return whether the background scheduler thread is alive."""
        return bool(self._thread and self._thread.is_alive())

    @property
    def scheduler_error(self) -> str | None:
        """Return the most recent fatal scheduler error, if any."""
        return self._scheduler_error

    def next_tick(self) -> MarketState:
        """Advance one persisted state node while the scheduler is paused."""
        return self._submit_control("next_tick")

    def _next_tick(self) -> MarketState:
        with self._advance_lock:
            state = self.status()
            if state.run_mode is not MarketRunMode.PAUSED:
                raise MarketStateError("next_tick 仅允许在暂停状态执行")
            if state.phase is MarketPhase.CLOSED:
                return self._prepare_next_day()
            if state.phase is MarketPhase.PRE_OPEN:
                return self._open_day()
            if state.phase is MarketPhase.CLOSING:
                return self._finish_close()
            state = self._advance_tick()
            if state.phase is MarketPhase.CLOSING:
                state = self._finish_close()
            return state

    def step(self) -> MarketState:
        """Finish the current or next complete trading day without waiting."""
        return self._submit_control("step")

    def _step(self) -> MarketState:
        with self._advance_lock:
            state = self.status()
            if state.run_mode is not MarketRunMode.PAUSED:
                raise MarketStateError("step 仅允许在暂停状态执行")
            if state.phase is MarketPhase.CLOSED:
                state = self._prepare_next_day()
            if state.phase is MarketPhase.PRE_OPEN:
                state = self._open_day()
            while state.phase is MarketPhase.TRADING:
                state = self._advance_tick()
            if state.phase is MarketPhase.CLOSING:
                state = self._finish_close()
            return state

    def status(self) -> MarketState:
        conn = self._open_worker_connection()
        try:
            state = dao.MarketStateDao(conn).get()
            self._validate_state(state)
            return state
        finally:
            self._close_worker_connection(conn)

    def on_close(self, handler) -> None:
        """Register a daily close handler."""
        self._on_close_handlers.append(handler)

    def recover(self) -> MarketState:
        """Recover persisted state before scheduling starts."""
        with self._advance_lock:
            conn = self._open_worker_connection()
            state_dao = dao.MarketStateDao(conn)
            guard_acquired = False
            try:
                guard_acquired = state_dao.acquire_market_write_guard()
                if not guard_acquired:
                    raise MarketStateError("无法取得行情写入栅栏")
                state = state_dao.get(for_update=True)
                self._validate_state(state)
                self._current_date = state.trade_date
                if state.phase is MarketPhase.PRE_OPEN:
                    quote_dao = dao.QuoteDao(conn)
                    tick_dao = dao.QuoteTickDao(conn)
                    latest_date = quote_dao.latest_date()
                    if latest_date and latest_date > state.trade_date:
                        raise MarketStateError("PRE_OPEN 阶段存在未来日期行情")
                    quote_count = quote_dao.count_by_date(state.trade_date)
                    tick_count = tick_dao.count_for_date(state.trade_date)
                    if quote_count or tick_count:
                        completed = replace(
                            state,
                            phase=MarketPhase.CLOSED,
                            current_tick=self._config.market_ticks_per_day,
                            next_action_at=None,
                            remaining_wait_ms=(
                                0
                                if state.run_mode is MarketRunMode.PAUSED
                                else None
                            ),
                        )
                        self._validate_market_snapshot(conn, completed)
                        next_date = self._next_trading_day(state.trade_date)
                        state_dao.update(
                            trade_date=next_date,
                            phase=MarketPhase.PRE_OPEN,
                            run_mode=state.run_mode,
                            current_tick=0,
                            generation=1,
                            remaining_wait_ms=None,
                            next_action_at=None,
                            version=state.version + 1,
                        )
                        state = state_dao.get()
                        self._validate_state(state)
                        self._validate_pre_open_snapshot(conn, state)
                        self._assert_leader_authority(conn)
                        conn.commit()
                        self._current_date = state.trade_date
                    else:
                        self._validate_pre_open_snapshot(conn, state)
                        self._validate_previous_market_day(conn, state)
                        self._assert_leader_authority(conn)
                        conn.commit()
                    return state
                if state.phase is MarketPhase.CLOSING:
                    self._validate_market_snapshot(conn, state)
                    self._assert_leader_authority(conn)
                    conn.commit()
                    return state
                if state.phase is MarketPhase.CLOSED:
                    self._validate_market_snapshot(conn, state)
                    self._assert_leader_authority(conn)
                    conn.commit()
                    return state

                stocks = dao.StockDao(conn).list_all_for_update()
                if not stocks:
                    raise MarketStateError("股票池为空，不能恢复盘中行情")
                quote_dao = dao.QuoteDao(conn)
                dao.QuoteTickDao(conn).delete_date(state.trade_date)
                quote_dao.delete_open_date(state.trade_date)
                if quote_dao.count_by_date(state.trade_date) != 0:
                    raise MarketStateError("盘中恢复发现当日已收盘日线，拒绝删除行情")
                for stock in stocks:
                    open_price, prev_close = self._opening_prices(
                        quote_dao, stock, state.trade_date
                    )
                    dao.StockDao(conn).prepare_open(stock.id, open_price, prev_close)
                state_dao.update(
                    trade_date=state.trade_date,
                    phase=MarketPhase.PRE_OPEN,
                    run_mode=state.run_mode,
                    current_tick=0,
                    generation=state.generation + 1,
                    remaining_wait_ms=None,
                    next_action_at=None,
                    version=state.version + 1,
                )
                result = state_dao.get()
                self._validate_state(result)
                self._validate_pre_open_snapshot(conn, result)
                self._assert_leader_authority(conn)
                conn.commit()
                return result
            except Exception:
                self._rollback_best_effort(conn)
                raise
            finally:
                if guard_acquired:
                    self._release_write_guard_best_effort(state_dao)
                self._close_worker_connection(conn)

    def _loop(self) -> None:
        try:
            while not self._stop.is_set():
                if not self._has_leader_lock():
                    raise MarketLeaderUnavailable("行情 leader 锁已丢失")
                self._process_control_commands()
                if self._stop.is_set():
                    break
                state = self.status()
                if state.run_mode is MarketRunMode.PAUSED:
                    self._wait_for_wake()
                    continue
                if state.phase is MarketPhase.PRE_OPEN:
                    self._open_day()
                    continue
                if state.phase is MarketPhase.CLOSING:
                    self._finish_close()
                    continue
                waited_version = self._wait_until(state)
                if waited_version is None:
                    continue
                with self._advance_lock:
                    state = self.status()
                    if (
                        state.version != waited_version
                        or state.run_mode is MarketRunMode.PAUSED
                    ):
                        continue
                    if state.phase is MarketPhase.TRADING:
                        state = self._advance_tick()
                        if state.phase is MarketPhase.CLOSING:
                            self._finish_close()
                    elif state.phase is MarketPhase.CLOSED:
                        self._prepare_next_day()
        except Exception as exc:
            self._scheduler_error = f"{type(exc).__name__}: {exc}"
            was_stopping = self._stop.is_set()
            self._stop.set()
            self._close_command_admission(exc)
            self._release_ready_lock()
            if not was_stopping:
                self._disable_trading_after_failure()
            self._logger.exception("行情线程异常终止")

    def _submit_control(self, action: str) -> MarketState:
        command = _ControlCommand(action=action, done=threading.Event())
        with self._commands_lock:
            if not self._accepting_commands or not self.scheduler_alive:
                raise MarketStateError("行情调度线程不可用")
            self._commands.put(command)
        self._wake.set()
        while not command.done.wait(timeout=1):
            if not self.scheduler_alive:
                raise MarketStateError("行情调度线程已停止")
        if command.error:
            raise command.error
        if command.result is None:
            raise MarketStateError("行情控制未返回状态")
        return command.result

    def _process_control_commands(self) -> None:
        actions = {
            "pause": self._pause,
            "resume": self._resume,
            "next_tick": self._next_tick,
            "step": self._step,
        }
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                return
            try:
                if not self._has_leader_lock():
                    raise MarketStateError("当前进程已失去行情 leader 锁")
                command.result = actions[command.action]()
            except Exception as exc:
                command.error = exc
            finally:
                command.done.set()

    def _fail_pending_commands(self, error: Exception | None = None) -> None:
        error = error or MarketStateError("行情调度线程已停止")
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                return
            command.error = error
            command.done.set()

    def _close_command_admission(self, error: Exception | None = None) -> None:
        with self._commands_lock:
            self._accepting_commands = False
            self._fail_pending_commands(error)

    def _disable_trading_after_failure(
        self, *, write_guard_timeout: int = 5
    ) -> None:
        """Best-effort fail-safe that persists PAUSED after scheduler failure."""
        conn = None
        state_dao = None
        guard_acquired = False
        try:
            conn = self._open_worker_connection(for_failure_pause=True)
            state_dao = dao.MarketStateDao(conn)
            guard_acquired = state_dao.acquire_market_write_guard(
                timeout_seconds=write_guard_timeout
            )
            if not guard_acquired:
                raise MarketStateError("无法取得行情写入栅栏")
            state = state_dao.get(for_update=True)
            ready_owner = state_dao.market_ready_owner()
            if (
                ready_owner is not None
                and ready_owner != self._leader_connection_id
            ):
                self._rollback_best_effort(conn)
                return
            if state.run_mode is MarketRunMode.PAUSED:
                conn.commit()
                return
            remaining_ms = None
            if state.phase in (MarketPhase.TRADING, MarketPhase.CLOSED):
                remaining_ms = (
                    max(
                        0,
                        int(
                            (state.next_action_at - self._clock.wall_now())
                            .total_seconds()
                            * 1000
                        ),
                    )
                    if state.next_action_at is not None
                    else 0
                )
            state_dao.update(
                trade_date=state.trade_date,
                phase=state.phase,
                run_mode=MarketRunMode.PAUSED,
                current_tick=state.current_tick,
                generation=state.generation,
                remaining_wait_ms=remaining_ms,
                next_action_at=None,
                version=state.version + 1,
            )
            conn.commit()
        except Exception:
            if conn is not None:
                self._rollback_best_effort(conn)
            self._logger.exception("行情故障后持久化暂停状态失败")
        finally:
            if guard_acquired and state_dao is not None:
                self._release_write_guard_best_effort(state_dao)
            if conn is not None:
                self._close_worker_connection(conn)

    def _open_day(self) -> MarketState:
        with self._advance_lock:
            conn = self._open_worker_connection()
            state_dao = dao.MarketStateDao(conn)
            guard_acquired = False
            try:
                guard_acquired = state_dao.acquire_market_write_guard()
                if not guard_acquired:
                    raise MarketStateError("无法取得行情写入栅栏")
                state = state_dao.get(for_update=True)
                self._validate_state(state)
                if state.phase is not MarketPhase.PRE_OPEN:
                    raise MarketStateError("当前阶段不能开盘")
                stock_dao = dao.StockDao(conn)
                quote_dao = dao.QuoteDao(conn)
                tick_dao = dao.QuoteTickDao(conn)
                stocks = stock_dao.list_all_for_update()
                if not stocks:
                    raise MarketStateError("股票池为空，不能开盘")
                self._validate_pre_open_snapshot(conn, state)
                self._validate_previous_market_day(conn, state)

                ticks: list[QuoteTick] = []
                for stock in stocks:
                    open_price, prev_close = self._opening_prices(
                        quote_dao, stock, state.trade_date
                    )
                    if open_price <= 0 or prev_close <= 0:
                        raise MarketStateError(f"股票 {stock.code} 的开盘基线无效")
                    stock_dao.prepare_open(stock.id, open_price, prev_close)
                    quote_dao.create_open(stock.id, state.trade_date, open_price)
                    ticks.append(
                        QuoteTick(0, stock.id, state.trade_date, 0, open_price)
                    )
                tick_dao.insert_many(ticks)
                next_action = self._next_action(
                    state.run_mode, self._config.market_tick_seconds
                )
                state_dao.update(
                    trade_date=state.trade_date,
                    phase=MarketPhase.TRADING,
                    run_mode=state.run_mode,
                    current_tick=0,
                    generation=state.generation,
                    remaining_wait_ms=self._paused_wait_ms(
                        state.run_mode, self._config.market_tick_seconds
                    ),
                    next_action_at=next_action,
                    version=state.version + 1,
                )
                result = state_dao.get()
                self._validate_state(result)
                self._validate_market_snapshot(conn, result)
                self._assert_market_authority(conn)
                conn.commit()
            except Exception:
                self._rollback_best_effort(conn)
                raise
            finally:
                if guard_acquired:
                    self._release_write_guard_best_effort(state_dao)
                self._close_worker_connection(conn)
            self._current_date = result.trade_date
            self._emit("market_open", result)
            return result

    def _advance_tick(self) -> MarketState:
        with self._advance_lock:
            conn = self._open_worker_connection()
            state_dao = dao.MarketStateDao(conn)
            guard_acquired = False
            try:
                guard_acquired = state_dao.acquire_market_write_guard()
                if not guard_acquired:
                    raise MarketStateError("无法取得行情写入栅栏")
                state = state_dao.get(for_update=True)
                self._validate_state(state)
                tick_count = self._config.market_ticks_per_day
                if (
                    state.phase is not MarketPhase.TRADING
                    or state.current_tick >= tick_count
                ):
                    raise MarketStateError("当前阶段不能推进价格 tick")
                next_tick = state.current_tick + 1
                stock_dao = dao.StockDao(conn)
                quote_dao = dao.QuoteDao(conn)
                tick_dao = dao.QuoteTickDao(conn)
                stocks = stock_dao.list_all_for_update()
                if not stocks:
                    raise MarketStateError("股票池为空，不能推进价格 tick")
                self._validate_market_snapshot(conn, state, stocks=stocks)
                previous_ticks = {
                    tick.stock_id: tick
                    for tick in tick_dao.find_market_tick(
                        state.trade_date, state.current_tick
                    )
                }
                model = self._price_model(state)
                ticks: list[QuoteTick] = []
                for stock in stocks:
                    previous = previous_ticks[stock.id]
                    price, limit_state = model.next_price(
                        stock,
                        state.trade_date,
                        next_tick,
                        previous.price,
                        previous.limit_state,
                    )
                    ticks.append(
                        QuoteTick(
                            0, stock.id, state.trade_date, next_tick,
                            price, limit_state,
                        )
                    )
                    stock_dao.update_current_price(stock.id, price)
                    quote_dao.update_from_tick(
                        stock.id, state.trade_date, price, next_tick
                    )
                tick_dao.insert_many(ticks)
                phase = (
                    MarketPhase.CLOSING
                    if next_tick == tick_count
                    else MarketPhase.TRADING
                )
                next_action = (
                    None
                    if phase is MarketPhase.CLOSING
                    else self._next_action(
                        state.run_mode, self._config.market_tick_seconds
                    )
                )
                state_dao.update(
                    trade_date=state.trade_date,
                    phase=phase,
                    run_mode=state.run_mode,
                    current_tick=next_tick,
                    generation=state.generation,
                    remaining_wait_ms=(
                        None
                        if phase is MarketPhase.CLOSING
                        else self._paused_wait_ms(
                            state.run_mode, self._config.market_tick_seconds
                        )
                    ),
                    next_action_at=next_action,
                    version=state.version + 1,
                )
                result = state_dao.get()
                self._validate_state(result)
                self._validate_market_snapshot(conn, result)
                self._assert_market_authority(conn)
                conn.commit()
            except Exception:
                self._rollback_best_effort(conn)
                raise
            finally:
                if guard_acquired:
                    self._release_write_guard_best_effort(state_dao)
                self._close_worker_connection(conn)
            self._emit("market_tick", result)
            return result

    def _finish_close(self) -> MarketState:
        with self._advance_lock:
            conn = self._open_worker_connection()
            state_dao = dao.MarketStateDao(conn)
            guard_acquired = False
            try:
                guard_acquired = state_dao.acquire_market_write_guard()
                if not guard_acquired:
                    raise MarketStateError("无法取得行情写入栅栏")
                state = state_dao.get(for_update=True)
                self._validate_state(state)
                tick_count = self._config.market_ticks_per_day
                if (
                    state.phase is not MarketPhase.CLOSING
                    or state.current_tick != tick_count
                ):
                    raise MarketStateError("当前阶段不能执行收盘")
                stocks = dao.StockDao(conn).list_all_for_update()
                self._validate_market_snapshot(conn, state, stocks=stocks)
                for handler in self._on_close_handlers:
                    self._raise_if_stopping()
                    handler(state.trade_date, conn=conn, stop_event=self._stop)
                stock_count = len(stocks)
                closed_count = dao.QuoteDao(conn).close_day(state.trade_date)
                if closed_count != stock_count:
                    raise RuntimeError("收盘日线数量与股票池不一致")
                wait_seconds = self._config.market_close_seconds
                if state.trade_date.weekday() == 4:
                    wait_seconds += self._config.market_weekend_extra_seconds
                state_dao.update(
                    trade_date=state.trade_date,
                    phase=MarketPhase.CLOSED,
                    run_mode=state.run_mode,
                    current_tick=tick_count,
                    generation=state.generation,
                    remaining_wait_ms=self._paused_wait_ms(
                        state.run_mode, wait_seconds
                    ),
                    next_action_at=self._next_action(state.run_mode, wait_seconds),
                    version=state.version + 1,
                )
                result = state_dao.get()
                self._validate_state(result)
                self._validate_market_snapshot(conn, result, stocks=stocks)
                self._assert_market_authority(conn)
                conn.commit()
            except Exception:
                self._rollback_best_effort(conn)
                raise
            finally:
                if guard_acquired:
                    self._release_write_guard_best_effort(state_dao)
                self._close_worker_connection(conn)
            self._emit("market_close", result)
            return result

    def _prepare_next_day(self) -> MarketState:
        with self._advance_lock:
            conn = self._open_worker_connection()
            state_dao = dao.MarketStateDao(conn)
            guard_acquired = False
            try:
                guard_acquired = state_dao.acquire_market_write_guard()
                if not guard_acquired:
                    raise MarketStateError("无法取得行情写入栅栏")
                state = state_dao.get(for_update=True)
                self._validate_state(state)
                if state.phase is not MarketPhase.CLOSED:
                    raise MarketStateError("当前阶段不能切换交易日")
                self._validate_market_snapshot(conn, state)
                next_date = self._next_trading_day(state.trade_date)
                state_dao.update(
                    trade_date=next_date,
                    phase=MarketPhase.PRE_OPEN,
                    run_mode=state.run_mode,
                    current_tick=0,
                    generation=1,
                    remaining_wait_ms=None,
                    next_action_at=None,
                    version=state.version + 1,
                )
                result = state_dao.get()
                self._validate_state(result)
                self._validate_pre_open_snapshot(conn, result)
                self._assert_market_authority(conn)
                conn.commit()
            except Exception:
                self._rollback_best_effort(conn)
                raise
            finally:
                if guard_acquired:
                    self._release_write_guard_best_effort(state_dao)
                self._close_worker_connection(conn)
            self._current_date = result.trade_date
            return result

    def _set_run_mode(self, run_mode: MarketRunMode) -> MarketState:
        with self._advance_lock:
            conn = self._open_worker_connection()
            state_dao = dao.MarketStateDao(conn)
            guard_acquired = False
            try:
                guard_acquired = state_dao.acquire_market_write_guard()
                if not guard_acquired:
                    raise MarketStateError("无法取得行情写入栅栏")
                state = state_dao.get(for_update=True)
                self._validate_state(state)
                if state.run_mode is run_mode:
                    conn.commit()
                    return state
                now = self._clock.wall_now()
                remaining_ms = state.remaining_wait_ms
                next_action = state.next_action_at
                if run_mode is MarketRunMode.PAUSED:
                    if next_action is not None:
                        remaining_ms = self._remaining_wait_ms(state, now)
                    next_action = None
                else:
                    if remaining_ms is not None:
                        next_action = now + timedelta(milliseconds=remaining_ms)
                    elif state.phase is MarketPhase.TRADING:
                        next_action = now + timedelta(
                            seconds=self._config.market_tick_seconds
                        )
                    elif state.phase is MarketPhase.CLOSED:
                        wait_seconds = self._config.market_close_seconds
                        if state.trade_date.weekday() == 4:
                            wait_seconds += self._config.market_weekend_extra_seconds
                        next_action = now + timedelta(seconds=wait_seconds)
                    remaining_ms = None
                state_dao.update(
                    trade_date=state.trade_date,
                    phase=state.phase,
                    run_mode=run_mode,
                    current_tick=state.current_tick,
                    generation=state.generation,
                    remaining_wait_ms=remaining_ms,
                    next_action_at=next_action,
                    version=state.version + 1,
                )
                result = state_dao.get()
                self._validate_state(result)
                if result.phase is MarketPhase.PRE_OPEN:
                    self._validate_pre_open_snapshot(conn, result)
                else:
                    self._validate_market_snapshot(conn, result)
                self._assert_market_authority(conn)
                conn.commit()
                return result
            except Exception:
                self._rollback_best_effort(conn)
                raise
            finally:
                if guard_acquired:
                    self._release_write_guard_best_effort(state_dao)
                self._close_worker_connection(conn)

    def _opening_prices(self, quote_dao, stock, trade_date: date):
        if trade_date == stock.benchmark_date:
            return stock.benchmark_open, stock.benchmark_prev_close
        previous_close = quote_dao.find_previous_close(stock.id, trade_date)
        if previous_close is None:
            raise MarketStateError(f"股票 {stock.code} 缺少上一交易日收盘价")
        return previous_close, previous_close

    def _validate_state(self, state: MarketState) -> None:
        tick_count = self._config.market_ticks_per_day
        valid_tick = (
            (state.phase is MarketPhase.PRE_OPEN and state.current_tick == 0)
            or (
                state.phase is MarketPhase.TRADING
                and 0 <= state.current_tick < tick_count
            )
            or (
                state.phase in (MarketPhase.CLOSING, MarketPhase.CLOSED)
                and state.current_tick == tick_count
            )
        )
        if not valid_tick:
            raise MarketStateError(
                f"非法行情状态: {state.phase.value}/tick {state.current_tick}"
            )
        if state.generation < 1 or state.version < 0:
            raise MarketStateError("行情 generation/version 非法")
        if state.remaining_wait_ms is not None and state.remaining_wait_ms < 0:
            raise MarketStateError("行情剩余等待时间不能为负数")
        if state.phase is MarketPhase.CLOSING:
            if state.next_action_at is not None or state.remaining_wait_ms is not None:
                raise MarketStateError("CLOSING 阶段不能包含调度等待")
            return
        if state.phase is MarketPhase.PRE_OPEN and state.next_action_at is not None:
            raise MarketStateError("PRE_OPEN 阶段不能包含下一动作时间")
        if state.phase is MarketPhase.PRE_OPEN and state.remaining_wait_ms is not None:
            raise MarketStateError("PRE_OPEN 阶段不能包含暂停剩余时间")
        if state.run_mode is MarketRunMode.RUNNING:
            if state.remaining_wait_ms is not None:
                raise MarketStateError("RUNNING 状态不能保存暂停剩余时间")
            if (
                state.phase in (MarketPhase.TRADING, MarketPhase.CLOSED)
                and state.next_action_at is None
            ):
                raise MarketStateError("RUNNING 行情缺少下一动作时间")
        else:
            if state.next_action_at is not None:
                raise MarketStateError("PAUSED 状态不能包含下一动作时间")
            if (
                state.phase in (MarketPhase.TRADING, MarketPhase.CLOSED)
                and state.remaining_wait_ms is None
            ):
                raise MarketStateError("PAUSED 行情缺少剩余等待时间")

    def _validate_pre_open_snapshot(self, conn, state: MarketState) -> None:
        quote_count = dao.QuoteDao(conn).count_by_date(state.trade_date)
        tick_count = dao.QuoteTickDao(conn).count_for_date(state.trade_date)
        if quote_count or tick_count:
            raise MarketStateError("PRE_OPEN 阶段存在当日残留行情数据")

    def _validate_previous_market_day(self, conn, state: MarketState) -> None:
        previous_date = dao.QuoteDao(conn).latest_date_before(state.trade_date)
        if previous_date is None:
            if state.trade_date != self._config.market_start_date:
                raise MarketStateError("PRE_OPEN 缺少上一交易日行情")
            return
        expected_previous = self._previous_trading_day(state.trade_date)
        if previous_date != expected_previous:
            raise MarketStateError("PRE_OPEN 的最近历史行情不是上一交易日")
        previous_closed = replace(
            state,
            trade_date=previous_date,
            phase=MarketPhase.CLOSED,
            current_tick=self._config.market_ticks_per_day,
            next_action_at=None,
            remaining_wait_ms=(
                0 if state.run_mode is MarketRunMode.PAUSED else None
            ),
        )
        self._validate_market_snapshot(conn, previous_closed)

    def _validate_market_snapshot(
        self,
        conn,
        state: MarketState,
        *,
        stocks=None,
    ) -> None:
        stocks = stocks or dao.StockDao(conn).list_all_for_update()
        if not stocks:
            raise MarketStateError("股票池为空")
        stock_by_id = {stock.id: stock for stock in stocks}
        tick_dao = dao.QuoteTickDao(conn)
        ticks = tick_dao.find_market_tick(state.trade_date, state.current_tick)
        tick_by_id = {tick.stock_id: tick for tick in ticks}
        if set(tick_by_id) != set(stock_by_id):
            raise MarketStateError("当前 tick 的全市场股票集合不完整")
        if tick_dao.count_after_tick(state.trade_date, state.current_tick):
            raise MarketStateError("行情数据包含超前 tick")
        expected_tick_rows = len(stocks) * (state.current_tick + 1)
        history = tick_dao.find_market_through_tick(
            state.trade_date, state.current_tick
        )
        if len(history) != expected_tick_rows:
            raise MarketStateError("当日 tick 历史序列不完整")
        prices_by_stock: dict[int, list[Decimal]] = {}
        for historical_tick in history:
            prices_by_stock.setdefault(historical_tick.stock_id, []).append(
                historical_tick.price
            )

        quotes = {
            quote.stock_id: quote
            for quote in dao.QuoteDao(conn).find_by_date(state.trade_date)
        }
        if set(quotes) != set(stock_by_id):
            raise MarketStateError("当日日线股票集合不完整")
        expected_status = (
            QuoteStatus.CLOSED
            if state.phase is MarketPhase.CLOSED
            else QuoteStatus.OPEN
        )
        for stock_id, stock in stock_by_id.items():
            tick = tick_by_id[stock_id]
            quote = quotes[stock_id]
            if tick.tick_no != state.current_tick:
                raise MarketStateError(f"股票 {stock.code} 的当前 tick 编号不一致")
            if quote.status is not expected_status:
                raise MarketStateError(f"股票 {stock.code} 的日线状态不一致")
            if quote.tick_count != state.current_tick:
                raise MarketStateError(f"股票 {stock.code} 的日线 tick_count 不一致")
            if quote.close != tick.price or stock.current_price != tick.price:
                raise MarketStateError(f"股票 {stock.code} 的价格快照不一致")
            prices = prices_by_stock.get(stock_id, [])
            if len(prices) != state.current_tick + 1:
                raise MarketStateError(f"股票 {stock.code} 的 tick 历史不完整")
            if (
                quote.open != prices[0]
                or quote.high != max(prices)
                or quote.low != min(prices)
            ):
                raise MarketStateError(f"股票 {stock.code} 的 OHLC 聚合不一致")

    def _price_model(self, state: MarketState) -> ThreeFactorPriceModel:
        return ThreeFactorPriceModel(
            base_seed=(
                self._seed_override
                if self._seed_override is not None
                else state.base_seed
            ),
            algorithm_version=state.algorithm_version,
            market_weight=self._config.market_factor_weight,
            industry_weight=self._config.industry_factor_weight,
            stock_weight=self._config.stock_factor_weight,
            trading_days_per_year=self._config.trading_days_per_year,
            ticks_per_day=self._config.market_ticks_per_day,
            daily_limit=self._config.daily_limit,
        )

    def _emit(self, kind: str, state: MarketState) -> None:
        if not self.event_callback:
            return
        try:
            event = MarketEvent(
                kind=kind,
                trade_date=state.trade_date,
                phase=state.phase,
                run_mode=state.run_mode,
                tick_no=state.current_tick,
                version=state.version,
                remaining_wait_ms=state.remaining_wait_ms,
                stocks=self._event_stocks(state.trade_date),
            )
            self.event_callback(event)
        except Exception:
            self._logger.exception("推送行情事件失败")

    def _event_stocks(self, trade_date: date) -> list[dict]:
        conn = self._open_worker_connection()
        try:
            quotes = {
                quote.stock_id: quote
                for quote in dao.QuoteDao(conn).find_by_date(trade_date)
            }
            ticks = dao.QuoteTickDao(conn).latest_by_stock(trade_date)
            return [
                {
                    "id": stock.id,
                    "code": stock.code,
                    "name": stock.name,
                    "price": str(stock.current_price),
                    "prev_close": str(stock.prev_close),
                    "open": str(quotes[stock.id].open) if stock.id in quotes else None,
                    "high": str(quotes[stock.id].high) if stock.id in quotes else None,
                    "low": str(quotes[stock.id].low) if stock.id in quotes else None,
                    "limit_state": (
                        ticks[stock.id].limit_state.value
                        if stock.id in ticks else LimitState.NONE.value
                    ),
                }
                for stock in dao.StockDao(conn).list_all()
            ]
        finally:
            self._close_worker_connection(conn)

    def _wait_for_wake(self) -> None:
        self._wake.wait()
        self._wake.clear()

    def _wait_until(self, state: MarketState) -> int | None:
        deadline = state.next_action_at
        if deadline is None:
            return state.version
        remaining_seconds = max(
            0.0, (deadline - self._clock.wall_now()).total_seconds()
        )
        self._wait_deadline_ns = (
            self._clock.monotonic_ns() + int(remaining_seconds * 1_000_000_000)
        )
        self._wait_version = state.version
        timeout = max(
            0.0,
            (self._wait_deadline_ns - self._clock.monotonic_ns()) / 1_000_000_000,
        )
        interrupted = self._wake.wait(timeout)
        self._wake.clear()
        completed_version = (
            state.version if not interrupted and not self._stop.is_set() else None
        )
        if completed_version is not None:
            self._wait_deadline_ns = None
            self._wait_version = None
        return completed_version

    def _remaining_wait_ms(self, state: MarketState, now: datetime) -> int:
        if (
            self._wait_deadline_ns is not None
            and self._wait_version == state.version
        ):
            return max(
                0,
                (self._wait_deadline_ns - self._clock.monotonic_ns()) // 1_000_000,
            )
        if state.next_action_at is None:
            return 0
        return max(0, int((state.next_action_at - now).total_seconds() * 1000))

    def _next_action(
        self, run_mode: MarketRunMode, seconds: int
    ) -> datetime | None:
        if run_mode is MarketRunMode.PAUSED:
            return None
        return self._clock.wall_now() + timedelta(seconds=seconds)

    @staticmethod
    def _paused_wait_ms(run_mode: MarketRunMode, seconds: int) -> int | None:
        return seconds * 1000 if run_mode is MarketRunMode.PAUSED else None

    @staticmethod
    def _next_trading_day(trade_date: date) -> date:
        next_date = trade_date + timedelta(days=1)
        while next_date.weekday() >= 5:
            next_date += timedelta(days=1)
        return next_date

    @staticmethod
    def _previous_trading_day(trade_date: date) -> date:
        previous_date = trade_date - timedelta(days=1)
        while previous_date.weekday() >= 5:
            previous_date -= timedelta(days=1)
        return previous_date

    def _gbm_next(
        self,
        price: Decimal,
        mu: Decimal,
        sigma: Decimal,
        dt: Decimal = Decimal(1),
    ) -> Decimal:
        """Legacy pure GBM helper retained for compatibility tests."""
        z = Decimal(str(self._rng.gauss(0, 1)))
        drift = mu - Decimal("0.5") * sigma ** 2
        diffusion = sigma * dt.sqrt() * z
        return price * (drift * dt + diffusion).exp()

    def _acquire_leader_lock(self) -> None:
        with self._leader_conn_lock:
            if self._is_leader:
                return
            conn = self._open_worker_connection()
            try:
                leader_lock = dao.MarketStateDao(conn).lock_name("engine")
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT GET_LOCK(%s, 0) AS acquired, "
                        "CONNECTION_ID() AS connection_id",
                        (leader_lock,),
                    )
                    row = cur.fetchone()
                if not row or row["acquired"] != 1:
                    raise MarketLeaderUnavailable("另一个进程已持有行情引擎单实例锁")
                self._leader_conn = conn
                self._leader_connection_id = int(row["connection_id"])
                self._is_leader = True
            except Exception:
                self._close_worker_connection(conn)
                raise

    def _acquire_ready_lock(self) -> None:
        with self._leader_conn_lock:
            if not self._leader_conn or not self._is_leader:
                raise MarketLeaderUnavailable("当前连接未持有行情 leader 锁")
            ready_lock = dao.MarketStateDao(self._leader_conn).lock_name("ready")
            with self._leader_conn.cursor() as cur:
                cur.execute(
                    "SELECT GET_LOCK(%s, 0) AS acquired",
                    (ready_lock,),
                )
                row = cur.fetchone()
            if not row or row["acquired"] != 1:
                raise MarketLeaderUnavailable("另一个行情 worker 已处于 ready 状态")

    def _release_ready_lock(self) -> None:
        with self._leader_conn_lock:
            if not self._leader_conn:
                return
            try:
                ready_lock = dao.MarketStateDao(self._leader_conn).lock_name("ready")
                with self._leader_conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (ready_lock,))
            except Exception:
                self._logger.warning("释放 market-ready 锁失败，连接关闭后由 MySQL 回收")

    def _assert_market_authority(self, conn) -> None:
        if self._leader_connection_id is None:
            return
        if self._stop.is_set():
            raise MarketStateError("行情调度正在停止，拒绝提交事务")
        owners = dao.MarketStateDao(conn).market_authority_owners()
        expected = (self._leader_connection_id, self._leader_connection_id)
        if owners != expected:
            raise MarketLeaderUnavailable("行情事务提交前已失去 market-ready 锁")

    def _assert_leader_authority(self, conn) -> None:
        if self._leader_connection_id is None:
            return
        if self._stop.is_set():
            raise MarketStateError("行情调度正在停止，拒绝提交恢复事务")
        leader_owner, _ = dao.MarketStateDao(conn).market_authority_owners()
        if leader_owner != self._leader_connection_id:
            raise MarketLeaderUnavailable("恢复事务提交前已失去 leader 锁")

    def _release_leader_lock(self) -> None:
        with self._leader_conn_lock:
            if not self._leader_conn:
                self._is_leader = False
                return
            try:
                lock_dao = dao.MarketStateDao(self._leader_conn)
                ready_lock = lock_dao.lock_name("ready")
                leader_lock = lock_dao.lock_name("engine")
                with self._leader_conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (ready_lock,))
                    cur.execute("SELECT RELEASE_LOCK(%s)", (leader_lock,))
            except Exception:
                self._logger.warning("释放行情 leader 锁失败，连接关闭后由 MySQL 回收")
            finally:
                self._close_worker_connection(self._leader_conn)
                self._leader_conn = None
                self._leader_connection_id = None
                self._is_leader = False

    def _has_leader_lock(self) -> bool:
        with self._leader_conn_lock:
            if not self._leader_conn or not self._is_leader:
                return False
            try:
                lock_dao = dao.MarketStateDao(self._leader_conn)
                leader_lock = lock_dao.lock_name("engine")
                ready_lock = lock_dao.lock_name("ready")
                with self._leader_conn.cursor() as cur:
                    cur.execute(
                        "SELECT IS_USED_LOCK(%s) AS owner, "
                        "IS_USED_LOCK(%s) AS ready_owner, "
                        "CONNECTION_ID() AS connection_id",
                        (leader_lock, ready_lock),
                    )
                    row = cur.fetchone()
                return bool(
                    row
                    and row["owner"] == row["connection_id"]
                    and row["ready_owner"] == row["connection_id"]
                )
            except Exception:
                return False

    def _require_leader(self) -> None:
        with self._leader_conn_lock:
            is_leader = self._is_leader and self.scheduler_alive
        if not is_leader:
            raise MarketStateError("当前进程不是行情 leader，不能执行控制操作")

    def _apply_limit(self, new_price: Decimal, prev_close: Decimal) -> Decimal:
        limit = self._config.daily_limit
        up = prev_close * (Decimal(1) + limit)
        down = prev_close * (Decimal(1) - limit)
        return round_money(max(down, min(up, new_price)))
