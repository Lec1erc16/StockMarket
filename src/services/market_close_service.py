"""Daily market-close orchestration shared by v1.0 and v2.0."""

from datetime import date

import src.dao as dao
from src.models import UserStatus
from .asset_calculator import AssetCalculator
from .close_hooks import hook_interest_accrual, hook_margin_call
from .liquidation_policy import get_liquidation_policy


def process_market_close(trade_date: date, conn=None, stop_event=None) -> None:
    """Run interest, margin-call, and bankruptcy policies for active users."""
    owns_connection = conn is None
    if owns_connection:
        conn = dao.get_connection()
    try:
        users = [
            user for user in dao.UserDao(conn).list_all()
            if user.status is UserStatus.ACTIVE
        ]
        for user in users:
            if stop_event is not None and stop_event.is_set():
                raise RuntimeError("行情收盘已取消")
            hook_interest_accrual(user, trade_date)
            if stop_event is not None and stop_event.is_set():
                raise RuntimeError("行情收盘已取消")
            hook_margin_call(user, trade_date)
            if stop_event is not None and stop_event.is_set():
                raise RuntimeError("行情收盘已取消")
            get_liquidation_policy(
                user,
                AssetCalculator(conn),
                conn=conn,
                trade_date=trade_date,
                tick_no=10,
            ).liquidate_if_needed(user.id)
        if owns_connection:
            conn.commit()
    except Exception:
        if owns_connection:
            conn.rollback()
        raise
    finally:
        if owns_connection:
            conn.close()
