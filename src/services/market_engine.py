"""Persisted intraday market state machine."""

import logging
import random
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

import src.dao as dao
from src.config.settings import app_config
from src.models import (
    LimitState,
    MarketPhase,
    MarketRunMode,
    MarketState,
    QuoteTick,
)
from src.utils.decimal_utils import round_money

from .three_factor_model import ThreeFactorPriceModel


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


class MarketEngine:
    def __init__(
        self,
        event_callback=None,
        seed: int | None = None,
        start_date: date | None = None,
    ) -> None:
        self.event_callback = event_callback
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._advance_lock = threading.RLock()
        self._current_date = start_date
        self._seed_override = seed
        self._rng = random.Random(seed)  # Compatibility for the legacy pure GBM API.
        self._on_close_handlers: list = []
        self._logger = logging.getLogger(__name__)
        self._leader_conn = None
        self._is_leader = False

    def start(self) -> MarketState:
        """Start the scheduler and switch persisted run mode to RUNNING."""
        if not self.start_scheduler():
            raise MarketStateError("当前进程不是行情 leader，不能启动行情")
        return self._set_run_mode(MarketRunMode.RUNNING)

    def start_scheduler(self) -> bool:
        """Start the worker without changing the persisted run mode."""
        if not self._thread or not self._thread.is_alive():
            try:
                self._acquire_leader_lock()
            except MarketLeaderUnavailable:
                self._logger.warning("当前进程以只读模式启动，行情 leader 位于其他进程")
                return False
            try:
                recovered = self.recover()
                if recovered.phase is MarketPhase.CLOSING:
                    self._finish_close()
            except Exception:
                self._release_leader_lock()
                raise
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        self._wake.set()
        return True

    def pause(self) -> MarketState:
        self._require_leader()
        state = self._set_run_mode(MarketRunMode.PAUSED)
        self._wake.set()
        self._emit("market_paused", state)
        return state

    def resume(self) -> MarketState:
        self._require_leader()
        state = self._set_run_mode(MarketRunMode.RUNNING)
        self._wake.set()
        self._emit("market_resumed", state)
        return state

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=5)
        if self._thread and self._thread.is_alive():
            self._logger.error("行情线程未在超时内退出，保留 leader 锁防止双实例推进")
            return
        self._release_leader_lock()

    @property
    def is_leader(self) -> bool:
        return self._is_leader

    def next_tick(self) -> MarketState:
        """Advance one persisted state node while the scheduler is paused."""
        self._require_leader()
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
        self._require_leader()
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
        conn = dao.get_connection()
        try:
            return dao.MarketStateDao(conn).get()
        finally:
            conn.close()

    def on_close(self, handler) -> None:
        """Register a daily close handler."""
        self._on_close_handlers.append(handler)

    def recover(self) -> MarketState:
        """Recover persisted state before scheduling starts."""
        with self._advance_lock:
            conn = dao.get_connection()
            try:
                state_dao = dao.MarketStateDao(conn)
                state = state_dao.get(for_update=True)
                self._current_date = state.trade_date
                if state.phase is MarketPhase.PRE_OPEN:
                    latest_closed = dao.QuoteDao(conn).latest_closed_date()
                    if latest_closed and latest_closed >= state.trade_date:
                        next_date = self._next_trading_day(latest_closed)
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
                        conn.commit()
                        state = state_dao.get()
                        self._current_date = state.trade_date
                    else:
                        conn.commit()
                    return state
                if state.phase is not MarketPhase.TRADING:
                    conn.commit()
                    return state

                stocks = dao.StockDao(conn).list_all_for_update()
                quote_dao = dao.QuoteDao(conn)
                dao.QuoteTickDao(conn).delete_date(state.trade_date)
                quote_dao.delete_open_date(state.trade_date)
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
                conn.commit()
                return state_dao.get()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _loop(self) -> None:
        try:
            while not self._stop.is_set():
                if not self._has_leader_lock():
                    self._logger.error("行情 leader 锁已丢失，停止调度")
                    self._stop.set()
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
                if not self._wait_until(state.next_action_at):
                    continue
                with self._advance_lock:
                    state = self.status()
                    if state.run_mode is MarketRunMode.PAUSED:
                        continue
                    if (
                        state.next_action_at is not None
                        and state.next_action_at > datetime.now()
                    ):
                        continue
                    if state.phase is MarketPhase.TRADING:
                        state = self._advance_tick()
                        if state.phase is MarketPhase.CLOSING:
                            self._finish_close()
                    elif state.phase is MarketPhase.CLOSED:
                        self._prepare_next_day()
        except Exception:
            self._logger.exception("行情线程异常终止")

    def _open_day(self) -> MarketState:
        with self._advance_lock:
            conn = dao.get_connection()
            try:
                state_dao = dao.MarketStateDao(conn)
                state = state_dao.get(for_update=True)
                if state.phase is not MarketPhase.PRE_OPEN:
                    raise MarketStateError("当前阶段不能开盘")
                stock_dao = dao.StockDao(conn)
                quote_dao = dao.QuoteDao(conn)
                tick_dao = dao.QuoteTickDao(conn)
                stocks = stock_dao.list_all_for_update()
                if not stocks:
                    raise MarketStateError("股票池为空，不能开盘")

                ticks: list[QuoteTick] = []
                for stock in stocks:
                    open_price, prev_close = self._opening_prices(
                        quote_dao, stock, state.trade_date
                    )
                    stock_dao.prepare_open(stock.id, open_price, prev_close)
                    quote_dao.create_open(stock.id, state.trade_date, open_price)
                    ticks.append(
                        QuoteTick(0, stock.id, state.trade_date, 0, open_price)
                    )
                tick_dao.insert_many(ticks)
                next_action = self._next_action(state.run_mode, app_config.market_tick_seconds)
                state_dao.update(
                    trade_date=state.trade_date,
                    phase=MarketPhase.TRADING,
                    run_mode=state.run_mode,
                    current_tick=0,
                    generation=state.generation,
                    remaining_wait_ms=self._paused_wait_ms(
                        state.run_mode, app_config.market_tick_seconds
                    ),
                    next_action_at=next_action,
                    version=state.version + 1,
                )
                conn.commit()
                result = state_dao.get()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            self._current_date = result.trade_date
            self._emit("market_open", result)
            return result

    def _advance_tick(self) -> MarketState:
        with self._advance_lock:
            conn = dao.get_connection()
            try:
                state_dao = dao.MarketStateDao(conn)
                state = state_dao.get(for_update=True)
                if state.phase is not MarketPhase.TRADING or state.current_tick >= 10:
                    raise MarketStateError("当前阶段不能推进价格 tick")
                next_tick = state.current_tick + 1
                stock_dao = dao.StockDao(conn)
                quote_dao = dao.QuoteDao(conn)
                tick_dao = dao.QuoteTickDao(conn)
                stocks = stock_dao.list_all_for_update()
                previous_ticks = tick_dao.latest_by_stock(state.trade_date)
                if len(previous_ticks) != len(stocks):
                    raise RuntimeError("上一 tick 的全市场数据不完整")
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
                    MarketPhase.CLOSING if next_tick == 10 else MarketPhase.TRADING
                )
                next_action = (
                    None
                    if phase is MarketPhase.CLOSING
                    else self._next_action(state.run_mode, app_config.market_tick_seconds)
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
                            state.run_mode, app_config.market_tick_seconds
                        )
                    ),
                    next_action_at=next_action,
                    version=state.version + 1,
                )
                conn.commit()
                result = state_dao.get()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            self._emit("market_tick", result)
            return result

    def _finish_close(self) -> MarketState:
        with self._advance_lock:
            conn = dao.get_connection()
            try:
                state_dao = dao.MarketStateDao(conn)
                state = state_dao.get(for_update=True)
                if state.phase is not MarketPhase.CLOSING or state.current_tick != 10:
                    raise MarketStateError("当前阶段不能执行收盘")
                for handler in self._on_close_handlers:
                    handler(state.trade_date, conn=conn)
                stock_count = len(dao.StockDao(conn).list_all_for_update())
                closed_count = dao.QuoteDao(conn).close_day(state.trade_date)
                if closed_count != stock_count:
                    raise RuntimeError("收盘日线数量与股票池不一致")
                wait_seconds = app_config.market_close_seconds
                if state.trade_date.weekday() == 4:
                    wait_seconds += app_config.market_weekend_extra_seconds
                state_dao.update(
                    trade_date=state.trade_date,
                    phase=MarketPhase.CLOSED,
                    run_mode=state.run_mode,
                    current_tick=10,
                    generation=state.generation,
                    remaining_wait_ms=self._paused_wait_ms(
                        state.run_mode, wait_seconds
                    ),
                    next_action_at=self._next_action(state.run_mode, wait_seconds),
                    version=state.version + 1,
                )
                conn.commit()
                result = state_dao.get()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            self._emit("market_close", result)
            return result

    def _prepare_next_day(self) -> MarketState:
        with self._advance_lock:
            conn = dao.get_connection()
            try:
                state_dao = dao.MarketStateDao(conn)
                state = state_dao.get(for_update=True)
                if state.phase is not MarketPhase.CLOSED:
                    raise MarketStateError("当前阶段不能切换交易日")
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
                conn.commit()
                result = state_dao.get()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            self._current_date = result.trade_date
            return result

    def _set_run_mode(self, run_mode: MarketRunMode) -> MarketState:
        with self._advance_lock:
            conn = dao.get_connection()
            try:
                state_dao = dao.MarketStateDao(conn)
                state = state_dao.get(for_update=True)
                if state.run_mode is run_mode:
                    conn.commit()
                    return state
                now = datetime.now()
                remaining_ms = state.remaining_wait_ms
                next_action = state.next_action_at
                if run_mode is MarketRunMode.PAUSED:
                    if next_action is not None:
                        remaining_ms = max(
                            0, int((next_action - now).total_seconds() * 1000)
                        )
                    next_action = None
                else:
                    if remaining_ms is not None:
                        next_action = now + timedelta(milliseconds=remaining_ms)
                    elif state.phase is MarketPhase.TRADING:
                        next_action = now + timedelta(
                            seconds=app_config.market_tick_seconds
                        )
                    elif state.phase is MarketPhase.CLOSED:
                        wait_seconds = app_config.market_close_seconds
                        if state.trade_date.weekday() == 4:
                            wait_seconds += app_config.market_weekend_extra_seconds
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
                conn.commit()
                return state_dao.get()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _opening_prices(self, quote_dao, stock, trade_date: date):
        if trade_date == stock.benchmark_date:
            return stock.benchmark_open, stock.benchmark_prev_close
        previous_close = quote_dao.find_previous_close(stock.id, trade_date)
        if previous_close is None:
            previous_close = stock.prev_close
        return previous_close, previous_close

    def _price_model(self, state: MarketState) -> ThreeFactorPriceModel:
        return ThreeFactorPriceModel(
            base_seed=(
                self._seed_override
                if self._seed_override is not None
                else state.base_seed
            ),
            algorithm_version=state.algorithm_version,
            market_weight=app_config.market_factor_weight,
            industry_weight=app_config.industry_factor_weight,
            stock_weight=app_config.stock_factor_weight,
            trading_days_per_year=app_config.trading_days_per_year,
            ticks_per_day=app_config.market_ticks_per_day,
            daily_limit=app_config.daily_limit,
        )

    def _emit(self, kind: str, state: MarketState) -> None:
        if not self.event_callback:
            return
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
        try:
            self.event_callback(event)
        except Exception:
            self._logger.exception("推送行情事件失败")

    @staticmethod
    def _event_stocks(trade_date: date) -> list[dict]:
        conn = dao.get_connection()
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
            conn.close()

    def _wait_for_wake(self) -> None:
        self._wake.wait()
        self._wake.clear()

    def _wait_until(self, deadline: datetime | None) -> bool:
        if deadline is None:
            return True
        timeout = max(0, (deadline - datetime.now()).total_seconds())
        interrupted = self._wake.wait(timeout)
        self._wake.clear()
        return not interrupted and not self._stop.is_set()

    @staticmethod
    def _next_action(run_mode: MarketRunMode, seconds: int) -> datetime | None:
        if run_mode is MarketRunMode.PAUSED:
            return None
        return datetime.now() + timedelta(seconds=seconds)

    @staticmethod
    def _paused_wait_ms(run_mode: MarketRunMode, seconds: int) -> int | None:
        return seconds * 1000 if run_mode is MarketRunMode.PAUSED else None

    @staticmethod
    def _next_trading_day(trade_date: date) -> date:
        next_date = trade_date + timedelta(days=1)
        while next_date.weekday() >= 5:
            next_date += timedelta(days=1)
        return next_date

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
        if self._is_leader:
            return
        conn = dao.get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT GET_LOCK('stockmarket:market-engine', 0) AS acquired")
                row = cur.fetchone()
            if not row or row["acquired"] != 1:
                raise MarketLeaderUnavailable("另一个进程已持有行情引擎单实例锁")
            self._leader_conn = conn
            self._is_leader = True
        except Exception:
            conn.close()
            raise

    def _release_leader_lock(self) -> None:
        if not self._leader_conn:
            self._is_leader = False
            return
        try:
            with self._leader_conn.cursor() as cur:
                cur.execute("SELECT RELEASE_LOCK('stockmarket:market-engine')")
        finally:
            self._leader_conn.close()
            self._leader_conn = None
            self._is_leader = False

    def _has_leader_lock(self) -> bool:
        if not self._leader_conn or not self._is_leader:
            return False
        try:
            with self._leader_conn.cursor() as cur:
                cur.execute(
                    "SELECT IS_USED_LOCK('stockmarket:market-engine') AS owner, "
                    "CONNECTION_ID() AS connection_id"
                )
                row = cur.fetchone()
            return bool(row and row["owner"] == row["connection_id"])
        except Exception:
            return False

    def _require_leader(self) -> None:
        if not self._has_leader_lock():
            raise MarketStateError("当前进程不是行情 leader，不能执行控制操作")

    @staticmethod
    def _apply_limit(new_price: Decimal, prev_close: Decimal) -> Decimal:
        limit = app_config.daily_limit
        up = prev_close * (Decimal(1) + limit)
        down = prev_close * (Decimal(1) - limit)
        return round_money(max(down, min(up, new_price)))
