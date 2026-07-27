"""Authenticated market and account WebSocket endpoints."""

import asyncio

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from src.dao import UserDao, get_connection
from src.services.auth_service import AuthError, AuthService
from .hub import websocket_hub


router = APIRouter(tags=["WebSocket"])


def _authenticate(token: str) -> int:
    try:
        user_id = AuthService.verify_token(token)
    except AuthError as exc:
        raise ValueError(str(exc)) from exc
    conn = get_connection()
    try:
        user = UserDao(conn).find_by_id(user_id)
    finally:
        conn.close()
    if not user or not user.can_trade:
        raise ValueError("账户不可用")
    return user_id


@router.websocket("/ws/market")
async def market_socket(websocket: WebSocket, token: str = Query(...)) -> None:
    try:
        _authenticate(token)
    except ValueError:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    websocket_hub.market_clients.add(websocket)
    try:
        data = await asyncio.to_thread(websocket_hub._status_snapshot)
        await websocket.send_json({"event": "market_status", "data": data})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        websocket_hub.market_clients.discard(websocket)


@router.websocket("/ws/account")
async def account_socket(websocket: WebSocket, token: str = Query(...)) -> None:
    try:
        user_id = _authenticate(token)
    except ValueError:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    websocket_hub.account_clients[websocket] = user_id
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        websocket_hub.account_clients.pop(websocket, None)
