"""每日收盘钩子（v2.0 扩展点）。

v1.0 为 no-op 空实现；v2.0 注入真实计息/强平逻辑，主流程零改动。
"""

from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.models import User


def hook_interest_accrual(user: "User", trade_date: date) -> None:
    """v1.0 no-op。v2.0：对融资融券持仓计息。"""
    return None


def hook_margin_call(user: "User", trade_date: date) -> None:
    """v1.0 no-op。v2.0：维持担保比例 < 110% → 强平部分仓位。"""
    return None
