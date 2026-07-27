"""清算策略（v2.0 关键扩展点）。

策略模式 + 工厂：
  - CashAccountPolicy   (v1.0)：总资产 < 初始资金 × 阈值 → 破产
  - MarginAccountPolicy (v2.0)：资不抵债破产；担保比 < 110% 强平

v1.0 因 users.margin_enabled 恒 0，工厂永远返回 CashAccountPolicy。
"""

from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal

import src.dao as dao
from src.models import UserStatus, PositionType, TradeType
from .asset_calculator import AssetCalculator
from .fee_calculator import FeeCalculator


class LiquidationPolicy(ABC):
    def __init__(
        self,
        calc: AssetCalculator,
        conn=None,
        trade_date: date | None = None,
        tick_no: int = 10,
    ) -> None:
        self.calc = calc
        self.conn = conn
        self.trade_date = trade_date
        self.tick_no = tick_no

    @abstractmethod
    def check_bankruptcy(self, user_id: int) -> bool:
        ...

    def liquidate_if_needed(self, user_id: int) -> bool:
        if self.check_bankruptcy(user_id):
            self.liquidate(user_id)
            return True
        return False

    @abstractmethod
    def liquidate(self, user_id: int) -> None:
        ...


class CashAccountPolicy(LiquidationPolicy):
    """v1.0 现金账户：总资产 < 初始资金 × 50% → 破产清算。"""

    def check_bankruptcy(self, user_id: int) -> bool:
        # 负债为 0 时 margin_ratio 返回 None，视为现金账户
        if self.calc.margin_ratio(user_id) is not None:
            return False
        return self.calc.total_assets(user_id) < self.calc.init_cash() * self.calc.threshold()

    def liquidate(self, user_id: int) -> None:
        conn = self.conn or dao.get_connection()
        owns_connection = self.conn is None
        try:
            udao = dao.UserDao(conn)
            pdao = dao.PositionDao(conn)
            sdao = dao.StockDao(conn)
            tdao = dao.TradeLogDao(conn)
            ldao = dao.LiquidationDao(conn)

            user = udao.find_by_id(user_id)
            positions = pdao.list_by_user(user_id)
            stocks = {s.id: s for s in sdao.list_all()}
            cash = Decimal(user.cash)
            cash_before = cash
            remaining_value = sum(
                (
                    Decimal(stocks[p.stock_id].current_price) * p.qty
                    for p in positions
                    if p.qty > 0 and p.stock_id in stocks
                ),
                Decimal(0),
            )

            for p in positions:
                if p.qty <= 0:
                    continue
                price = Decimal(stocks[p.stock_id].current_price)
                amount = price * p.qty
                fee = FeeCalculator.total(amount, is_sell=True)
                cash += amount - fee
                remaining_value -= amount
                tdao.insert(self._mk_log(user_id, p.stock_id, "SELL", price,
                                         p.qty, fee, amount - fee,
                                         cash + remaining_value,
                                         self.trade_date, self.tick_no))
                pdao.delete(user_id, p.stock_id, p.position_type)

            udao.update_cash(user_id, cash)
            udao.update_status(user_id, UserStatus.BANKRUPT)
            ldao.insert(user_id, cash, self.calc.threshold(), cash_before,
                        "CASH_THRESHOLD", self.trade_date)
            if owns_connection:
                conn.commit()
        except Exception:
            if owns_connection:
                conn.rollback()
            raise
        finally:
            if owns_connection:
                conn.close()

    @staticmethod
    def _mk_log(
        user_id, stock_id, direction, price, qty, fee, net, cash,
        trade_date=None, tick_no=10,
    ):
        from src.models import TradeLog
        return TradeLog(
            id=0, user_id=user_id, stock_id=stock_id, direction=direction,
            trade_type=TradeType.LIQUIDATION, price=price, qty=qty, fee=fee,
            net_amount=net, total_assets=cash, total_liabilities=Decimal(0),
            trade_date=trade_date, tick_no=tick_no,
        )


class MarginAccountPolicy(LiquidationPolicy):
    """[v2.0] 负债账户：资不抵债破产；担保比 < 110% 强平。"""

    MARGIN_CALL_LINE = Decimal("1.10")

    def check_bankruptcy(self, user_id: int) -> bool:
        if self.calc.total_liabilities(user_id) == 0:
            return False
        return self.calc.total_assets(user_id) < self.calc.total_liabilities(user_id)

    def check_margin_call(self, user_id: int) -> bool:
        ratio = self.calc.margin_ratio(user_id)
        return ratio is not None and ratio < self.MARGIN_CALL_LINE

    def liquidate(self, user_id: int) -> None:
        # v2.0 实现：全部平仓 → 标记破产。具体见 v2.0 任务。
        raise NotImplementedError("MarginAccountPolicy.liquidate 由 v2.0 实现")


def get_liquidation_policy(
    user,
    calc: AssetCalculator | None = None,
    conn=None,
    trade_date: date | None = None,
    tick_no: int = 10,
) -> LiquidationPolicy:
    """工厂：按 users.margin_enabled 选择策略。v1.0 恒返回 CashAccountPolicy。"""
    calc = calc or AssetCalculator()
    if getattr(user, "margin_enabled", False):
        return MarginAccountPolicy(calc, conn, trade_date, tick_no)
    return CashAccountPolicy(calc, conn, trade_date, tick_no)
