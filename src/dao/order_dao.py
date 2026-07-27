"""订单数据访问。"""

from typing import Optional
import pymysql

from src.models import Order, OrderDirection, OrderStatus
from src.models import TradeType


class OrderDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def create(self, o: Order) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO orders(user_id, stock_id, direction, trade_type, "
                "price, qty, fee, net_amount, status, trade_date, tick_no) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (o.user_id, o.stock_id, o.direction.value, o.trade_type.value,
                 o.price, o.qty, o.fee, o.net_amount, o.status.value,
                 o.trade_date, o.tick_no),
            )
        return cur.lastrowid

    def find_by_id(self, order_id: int) -> Optional[Order]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM orders WHERE id=%s", (order_id,))
            row = cur.fetchone()
        return self._to_entity(row) if row else None

    def list_by_user(self, user_id: int, limit: int = 100) -> list[Order]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM orders WHERE user_id=%s ORDER BY created_at DESC LIMIT %s",
                (user_id, limit),
            )
            rows = cur.fetchall()
        return [self._to_entity(r) for r in rows]

    @staticmethod
    def _to_entity(row: dict) -> Order:
        return Order(
            id=row["id"], user_id=row["user_id"], stock_id=row["stock_id"],
            direction=OrderDirection(row["direction"]),
            trade_type=TradeType(row["trade_type"]), price=row["price"],
            qty=row["qty"], fee=row["fee"], net_amount=row["net_amount"],
            status=OrderStatus(row["status"]), created_at=row["created_at"],
            trade_date=row["trade_date"], tick_no=row["tick_no"],
        )
