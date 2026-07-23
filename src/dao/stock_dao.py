"""股票数据访问。"""

from typing import Optional
import pymysql

from src.models import Stock


class StockDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def find_by_id(self, stock_id: int) -> Optional[Stock]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM stocks WHERE id=%s", (stock_id,))
            row = cur.fetchone()
        return self._to_entity(row) if row else None

    def find_by_code(self, code: str) -> Optional[Stock]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM stocks WHERE code=%s", (code,))
            row = cur.fetchone()
        return self._to_entity(row) if row else None

    def list_all(self) -> list[Stock]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM stocks ORDER BY id")
            rows = cur.fetchall()
        return [self._to_entity(r) for r in rows]

    def update_price(self, stock_id: int, current_price, prev_close) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE stocks SET current_price=%s, prev_close=%s, "
                "updated_at=NOW() WHERE id=%s",
                (current_price, prev_close, stock_id),
            )
        self.conn.commit()

    @staticmethod
    def _to_entity(row: dict) -> Stock:
        return Stock(
            id=row["id"], code=row["code"], name=row["name"],
            industry=row["industry"], current_price=row["current_price"],
            init_price=row["init_price"], mu=row["mu"], sigma=row["sigma"],
            prev_close=row["prev_close"], updated_at=row["updated_at"],
        )
