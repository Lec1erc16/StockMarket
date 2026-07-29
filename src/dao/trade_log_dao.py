"""交易流水数据访问。"""

from typing import Optional
import pymysql

from src.models import TradeLog, TradeType


class TradeLogDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def insert(self, t: TradeLog) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO trade_log(user_id, stock_id, direction, trade_type, "
                "price, qty, fee, net_amount, total_assets, total_liabilities, "
                "trade_date, tick_no) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (t.user_id, t.stock_id, t.direction, t.trade_type.value,
                 t.price, t.qty, t.fee, t.net_amount, t.total_assets,
                  t.total_liabilities, t.trade_date, t.tick_no),
            )
        return cur.lastrowid

    def list_by_user(self, user_id: int, limit: int = 200) -> list[TradeLog]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM trade_log WHERE user_id=%s ORDER BY created_at DESC LIMIT %s",
                (user_id, limit),
            )
            rows = cur.fetchall()
        return [self._to_entity(r) for r in rows]

    def list_all(self, limit: int = 500) -> list[TradeLog]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM trade_log ORDER BY created_at DESC LIMIT %s", (limit,))
            rows = cur.fetchall()
        return [self._to_entity(r) for r in rows]

    @staticmethod
    def _to_entity(row: dict) -> TradeLog:
        return TradeLog(
            id=row["id"], user_id=row["user_id"], stock_id=row["stock_id"],
            direction=row["direction"], trade_type=TradeType(row["trade_type"]),
            price=row["price"], qty=row["qty"], fee=row["fee"],
            net_amount=row["net_amount"], total_assets=row["total_assets"],
            total_liabilities=row["total_liabilities"], trade_date=row["trade_date"],
            tick_no=row["tick_no"],
            created_at=row["created_at"],
        )
