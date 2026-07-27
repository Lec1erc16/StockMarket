"""Thread-safe bridge from MarketEngine to WebSocket clients."""

import asyncio
from datetime import date
from decimal import Decimal

from fastapi import WebSocket

from src.config import app_config
from src.dao import StockDao, get_connection
from src.services import AssetCalculator


class WebSocketHub:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.market_clients: set[WebSocket] = set()
        self.account_clients: dict[WebSocket, int] = {}

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    def publish_from_thread(self, event) -> None:
        if self.loop and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self.broadcast_close(event.trade_date), self.loop)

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

    @staticmethod
    async def _broadcast(clients: set[WebSocket], message: dict) -> None:
        for websocket in list(clients):
            try:
                await websocket.send_json(message)
            except Exception:
                clients.discard(websocket)

    @staticmethod
    def _market_snapshot(trade_date: date) -> dict:
        conn = get_connection()
        try:
            stocks = [
                {
                    "id": s.id,
                    "code": s.code,
                    "name": s.name,
                    "price": str(s.current_price),
                    "prev_close": str(s.prev_close),
                }
                for s in StockDao(conn).list_all()
            ]
        finally:
            conn.close()
        return {"trade_date": trade_date.isoformat(), "stocks": stocks}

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
