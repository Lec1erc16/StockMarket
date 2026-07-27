"""Daily market-close orchestration shared by v1.0 and v2.0."""

from datetime import date

import src.dao as dao
from src.models import UserStatus
from .asset_calculator import AssetCalculator
from .close_hooks import hook_interest_accrual, hook_margin_call
from .liquidation_policy import get_liquidation_policy


def process_market_close(trade_date: date) -> None:
    """Run interest, margin-call, and bankruptcy policies for active users."""
    conn = dao.get_connection()
    try:
        users = [
            user for user in dao.UserDao(conn).list_all()
            if user.status is UserStatus.ACTIVE
        ]
    finally:
        conn.close()

    for user in users:
        hook_interest_accrual(user, trade_date)
        hook_margin_call(user, trade_date)
        get_liquidation_policy(user, AssetCalculator()).liquidate_if_needed(user.id)
