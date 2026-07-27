"""Thread-safe bridge from MarketEngine to WebSocket clients."""

import asyncio
from datetime import date
from decimal import Decimal

from fastapi import WebSocket

from src.config import app_config
from src.dao import MarketStateDao, QuoteDao, QuoteTickDao, StockDao, get_connection
from src.services import AssetCalculator


class WebSocketHub:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.market_clients: set[WebSocket] = set()
        self.account_clients: dict[WebSocket, int] = {}
        self._broadcast_lock: asyncio.Lock | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self._broadcast_lock = asyncio.Lock()

    def publish_from_thread(self, event) -> None:
        if self.loop and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self.broadcast_market(event), self.loop)

    async def broadcast_market(self, event) -> None:
        lock = self._broadcast_lock
        if lock is None:
            return
        async with lock:
            market_data = {
                "trade_date": event.trade_date.isoformat(),
                "phase": event.phase.value,
                "run_mode": event.run_mode.value,
                "tick_no": event.tick_no,
                "tick_count": 10,
                "can_trade": (
                    event.phase.value == "TRADING"
                    and event.run_mode.value == "RUNNING"
                ),
                "remaining_wait_ms": event.remaining_wait_ms,
                "version": event.version,
                "stocks": event.stocks,
            }
            await self._broadcast(self.market_clients, {
                "event": event.kind,
                "data": market_data,
            })
            if event.kind == "market_close":
                await self._broadcast_assets(event)

    async def broadcast_close(self, trade_date: date) -> None:
        market_data = await asyncio.to_thread(self._market_snapshot, trade_date)
        await self._broadcast(self.market_clients, {
            "event": "market_close",
            "data": market_data,
        })
        for websocket, user_id in list(self.account_clients.items()):
            try:
                data = await asyncio.to_thread(self._asset_snapshot, user_id)
                await websocket.send_json({"event": "asset_update", "data": data})
            except Exception:
                self.account_clients.pop(websocket, None)

    async def _broadcast_assets(self, event) -> None:
        for websocket, user_id in list(self.account_clients.items()):
            try:
                data = await asyncio.to_thread(self._asset_snapshot, user_id)
                data.update({
                    "trade_date": event.trade_date.isoformat(),
                    "tick_no": event.tick_no,
                    "version": event.version,
                })
                await websocket.send_json({"event": "asset_update", "data": data})
            except Exception:
                self.account_clients.pop(websocket, None)

    @staticmethod
    async def _broadcast(clients: set[WebSocket], message: dict) -> None:
        for websocket in list(clients):
            try:
                await websocket.send_json(message)
            except Exception:
                clients.discard(websocket)

    @staticmethod
    def _market_snapshot(trade_date: date, conn=None) -> dict:
        owns_connection = conn is None
        if owns_connection:
            conn = get_connection()
        try:
            quotes = {
                quote.stock_id: quote
                for quote in QuoteDao(conn).find_by_date(trade_date)
            }
            ticks = QuoteTickDao(conn).latest_by_stock(trade_date)
            stocks = [
                {
                    "id": s.id,
                    "code": s.code,
                    "name": s.name,
                    "price": str(s.current_price),
                    "prev_close": str(s.prev_close),
                    "open": str(quotes[s.id].open) if s.id in quotes else None,
                    "high": str(quotes[s.id].high) if s.id in quotes else None,
                    "low": str(quotes[s.id].low) if s.id in quotes else None,
                    "limit_state": (
                        ticks[s.id].limit_state.value if s.id in ticks else "NONE"
                    ),
                }
                for s in StockDao(conn).list_all()
            ]
        finally:
            if owns_connection:
                conn.close()
        return {"trade_date": trade_date.isoformat(), "stocks": stocks}

    @staticmethod
    def _status_snapshot() -> dict:
        conn = get_connection()
        try:
            state = MarketStateDao(conn).get()
            data = WebSocketHub._market_snapshot(state.trade_date, conn)
            data.update({
                "phase": state.phase.value,
                "run_mode": state.run_mode.value,
                "tick_no": state.current_tick,
                "tick_count": 10,
                "can_trade": (
                    state.phase.value == "TRADING"
                    and state.run_mode.value == "RUNNING"
                ),
                "remaining_wait_ms": state.remaining_wait_ms,
                "version": state.version,
            })
            return data
        finally:
            conn.close()

    @staticmethod
    def _asset_snapshot(user_id: int) -> dict:
        calc = AssetCalculator()
        total = calc.total_assets(user_id)
        liabilities = calc.total_liabilities(user_id)
        ratio = calc.margin_ratio(user_id)
        return {
            "cash": str(calc.cash(user_id)),
            "total_assets": str(total),
            "total_liabilities": str(liabilities),
            "net_assets": str(total - liabilities),
            "margin_ratio": str(ratio) if ratio is not None else None,
            "roi": str(
                ((total - app_config.init_cash) / app_config.init_cash * Decimal(100))
            ),
        }


websocket_hub = WebSocketHub()
