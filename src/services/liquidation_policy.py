"""清算策略（v2.0 关键扩展点）。

策略模式 + 工厂：
  - CashAccountPolicy   (v1.0)：总资产 < 初始资金 × 阈值 → 破产
  - MarginAccountPolicy (v2.0)：资不抵债破产；担保比 < 110% 强平

v1.0 因 users.margin_enabled 恒 0，工厂永远返回 CashAccountPolicy。
"""

from abc import ABC, abstractmethod
from decimal import Decimal

import src.dao as dao
from src.models import UserStatus, PositionType, TradeType
from .asset_calculator import AssetCalculator
from .fee_calculator import FeeCalculator


class LiquidationPolicy(ABC):
    def __init__(self, calc: AssetCalculator) -> None:
        self.calc = calc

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
        conn = dao.get_connection()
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

            for p in positions:
                if p.qty <= 0:
                    continue
                price = Decimal(stocks[p.stock_id].current_price)
                amount = price * p.qty
                fee = FeeCalculator.total(amount, is_sell=True)
                cash += amount - fee
                tdao.insert(self._mk_log(user_id, p.stock_id, "SELL", price,
                                         p.qty, fee, amount - fee, cash))
                pdao.delete(user_id, p.stock_id, p.position_type)

            udao.update_cash(user_id, cash)
            udao.update_status(user_id, UserStatus.BANKRUPT)
            ldao.insert(user_id, self.calc.total_assets(user_id),
                        self.calc.threshold(), cash, "CASH_THRESHOLD")
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _mk_log(user_id, stock_id, direction, price, qty, fee, net, cash):
        from src.models import TradeLog
        return TradeLog(
            id=0, user_id=user_id, stock_id=stock_id, direction=direction,
            trade_type=TradeType.LIQUIDATION, price=price, qty=qty, fee=fee,
            net_amount=net, total_assets=cash, total_liabilities=Decimal(0),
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


def get_liquidation_policy(user, calc: AssetCalculator | None = None) -> LiquidationPolicy:
    """工厂：按 users.margin_enabled 选择策略。v1.0 恒返回 CashAccountPolicy。"""
    calc = calc or AssetCalculator()
    if getattr(user, "margin_enabled", False):
        return MarginAccountPolicy(calc)
    return CashAccountPolicy(calc)
