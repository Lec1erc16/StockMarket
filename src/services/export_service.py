"""导出服务：交易流水导出 CSV（UTF-8 BOM，兼容 Excel 中文）。"""

import csv
from decimal import Decimal
from typing import Optional

import src.dao as dao
from src.models import TradeLog


class ExportService:
    HEADER = [
        "时间", "股票代码", "股票名称", "方向", "类型",
        "价格", "数量", "费用", "净额", "总资产", "交易日",
    ]

    def __init__(self, conn=None) -> None:
        self._conn = conn
        self._owns = conn is not None

    def _get_conn(self):
        return self._conn if self._owns else dao.get_connection()

    def export_user(self, user_id: int, path: str) -> int:
        conn = self._get_conn()
        try:
            logs = dao.TradeLogDao(conn).list_by_user(user_id, limit=10000)
            stocks = {s.id: s for s in dao.StockDao(conn).list_all()}
            return self._write(logs, stocks, path)
        finally:
            if not self._owns:
                conn.close()

    def export_all(self, path: str, admin_id: Optional[int] = None) -> int:
        conn = self._get_conn()
        try:
            logs = dao.TradeLogDao(conn).list_all(limit=100000)
            stocks = {s.id: s for s in dao.StockDao(conn).list_all()}
            return self._write(logs, stocks, path)
        finally:
            if not self._owns:
                conn.close()

    @classmethod
    def _write(cls, logs: list[TradeLog], stocks: dict, path: str) -> int:
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(cls.HEADER)
            for t in logs:
                s = stocks.get(t.stock_id)
                writer.writerow([
                    t.created_at,
                    s.code if s else "",
                    s.name if s else "",
                    t.direction,
                    t.trade_type.value,
                    t.price, t.qty, t.fee, t.net_amount,
                    t.total_assets, t.trade_date,
                ])
        return len(logs)
