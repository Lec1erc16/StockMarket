"""资产计算服务（v2.0 关键扩展点）。

契约：
  - v1.0：total_liabilities() 返回 0；margin_ratio() 返回 None。
  - v2.0：重写 total_liabilities() 返回融资本息 + 融券市值，
          margin_ratio() 自动适配；其余依赖者无需改动。
"""

from decimal import Decimal
from typing import Optional

import src.dao as dao
from src.config.settings import app_config


class AssetCalculator:
    def __init__(self, conn=None) -> None:
        self._conn = conn
        self._owns = conn is not None

    def _get_conn(self):
        return self._conn if self._owns else dao.get_connection()

    def cash(self, user_id: int) -> Decimal:
        conn = self._get_conn()
        try:
            user = dao.UserDao(conn).find_by_id(user_id)
            return Decimal(user.cash) if user else Decimal(0)
        finally:
            if not self._owns:
                conn.close()

    def position_value(self, user_id: int) -> Decimal:
        """Σ(持仓数量 × 现价)，仅计 LONG（现金）持仓。"""
        conn = self._get_conn()
        try:
            positions = dao.PositionDao(conn).list_by_user(user_id)
            stocks = {s.id: s for s in dao.StockDao(conn).list_all()}
            total = Decimal(0)
            for p in positions:
                if p.qty <= 0:
                    continue
                price = stocks[p.stock_id].current_price if p.stock_id in stocks else Decimal(0)
                total += Decimal(price) * p.qty
            return total
        finally:
            if not self._owns:
                conn.close()

    def total_assets(self, user_id: int) -> Decimal:
        return self.cash(user_id) + self.position_value(user_id)

    def total_liabilities(self, user_id: int) -> Decimal:
        """[v2.0 重写点] v1.0 恒返回 0。"""
        return Decimal(0)

    def net_assets(self, user_id: int) -> Decimal:
        return self.total_assets(user_id) - self.total_liabilities(user_id)

    def margin_ratio(self, user_id: int) -> Optional[Decimal]:
        """维持担保比例 = 总资产 / 总负债。负债为 0 返回 None。"""
        liabilities = self.total_liabilities(user_id)
        if liabilities == 0:
            return None
        return self.total_assets(user_id) / liabilities

    def init_cash(self) -> Decimal:
        return app_config.init_cash

    def threshold(self) -> Decimal:
        return app_config.bankrupt_threshold
