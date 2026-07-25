"""行情引擎：GBM 股价模拟 + 加速时间推进。

时间机制：虚拟时间 1 分钟 = 1 个交易日（time_speed 配置）。
后台线程按真实秒数推进虚拟交易日，每个交易日：
  1. 用 GBM 生成新收盘价
  2. 应用涨跌停 ±10% 钳制
  3. 写入 quotes，更新 stocks.current_price/prev_close
  4. 触发收盘钩子 on_close（清算/计息/强平）
"""

import logging
import random
import threading
import time
from dataclasses import dataclass
from decimal import Decimal

import src.dao as dao
from src.config.settings import app_config


@dataclass
class MarketEvent:
    """Event emitted by the market engine after a state change."""
    kind: str            # "close" | "paused" | "resumed"
    trade_date: int = 0
    stock_id: int = 0
    price: Decimal = Decimal(0)


class MarketEngine:
    def __init__(self, event_callback=None, seed: int | None = None) -> None:
        # Web 模式由行情线程调用同步回调 cb(MarketEvent)。实现方负责线程安全。
        self.event_callback = event_callback
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._current_date = 0
        self._rng = random.Random(seed)
        self._on_close_handlers: list = []

    # —— 控制接口 ——
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._paused.clear()
        # 从数据库恢复当前交易日，避免与已有 quotes 冲突
        try:
            conn = dao.get_connection()
            try:
                latest = dao.QuoteDao(conn).latest_date()
                if latest > self._current_date:
                    self._current_date = latest
            finally:
                conn.close()
        except Exception:
            pass
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def pause(self) -> None:
        self._paused.set()

    def resume(self) -> None:
        self._paused.clear()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def step(self) -> None:
        """管理员手动推进 1 个虚拟交易日。"""
        self._advance_one_day()

    def on_close(self, handler) -> None:
        """注册收盘钩子（清算/计息等）。"""
        self._on_close_handlers.append(handler)

    # —— 主循环 ——
    def _loop(self) -> None:
        interval = app_config.time_speed  # 真实秒数 = 1 虚拟日
        while not self._stop.is_set():
            if self._paused.wait(timeout=0.1):
                if self._stop.is_set():
                    break
                continue  # 暂停中
            self._advance_one_day()
            time.sleep(interval)

    def _advance_one_day(self) -> None:
        self._current_date += 1
        conn = dao.get_connection()
        try:
            stocks = dao.StockDao(conn).list_all()
            sdao = dao.StockDao(conn)
            qdao = dao.QuoteDao(conn)
            for s in stocks:
                new_price = self._gbm_next(s.current_price, s.mu, s.sigma)
                new_price = self._apply_limit(new_price, s.prev_close)
                o = h = l = new_price
                sdao.update_price(s.id, new_price, s.current_price)
                qdao.insert(s.id, self._current_date, o, h, l, new_price)
            conn.commit()
        finally:
            conn.close()

        # 触发收盘钩子（清算/计息/强平）
        for h in self._on_close_handlers:
            h(self._current_date)

        evt = MarketEvent(kind="close", trade_date=self._current_date)
        if self.event_callback:
            try:
                self.event_callback(evt)
            except Exception:
                # 推送失败不应中断行情主循环
                logging.getLogger(__name__).exception("推送行情事件失败")

    # —— GBM 核心 ——
    def _gbm_next(self, price: Decimal, mu: Decimal, sigma: Decimal,
                 dt: Decimal = Decimal(1)) -> Decimal:
        """S(t+dt) = S(t) * exp((mu - 0.5 sigma^2) dt + sigma sqrt(dt) Z)。"""
        z = Decimal(str(self._rng.gauss(0, 1)))
        drift = mu - Decimal("0.5") * sigma ** 2
        diffusion = sigma * dt.sqrt() * z
        exponent = drift * dt + diffusion
        return price * exponent.exp()

    @staticmethod
    def _apply_limit(new_price: Decimal, prev_close: Decimal) -> Decimal:
        """涨跌停钳制：±daily_limit。返回 Decimal（按分取整）。"""
        limit = app_config.daily_limit
        up = prev_close * (Decimal(1) + limit)
        down = prev_close * (Decimal(1) - limit)
        clamped = max(down, min(up, new_price))
        return clamped.quantize(Decimal("0.01"))
