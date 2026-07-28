"""持仓数据访问。"""

from typing import Optional
import pymysql

from src.models import Position, PositionType


class PositionDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def find(self, user_id: int, stock_id: int,
             ptype: PositionType = PositionType.LONG) -> Optional[Position]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM positions "
                "WHERE user_id=%s AND stock_id=%s AND position_type=%s",
                (user_id, stock_id, ptype.value),
            )
            row = cur.fetchone()
        return self._to_entity(row) if row else None

    def list_by_user(self, user_id: int) -> list[Position]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM positions WHERE user_id=%s ORDER BY stock_id",
                        (user_id,))
            rows = cur.fetchall()
        return [self._to_entity(r) for r in rows]

    def has_any(self, user_id: int) -> bool:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM positions WHERE user_id=%s LIMIT 1",
                (user_id,),
            )
            return cur.fetchone() is not None

    def list_all(self) -> list[Position]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM positions ORDER BY user_id, stock_id")
            rows = cur.fetchall()
        return [self._to_entity(r) for r in rows]

    def upsert(self, pos: Position) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "REPLACE INTO positions(user_id, stock_id, qty, avg_cost, "
                "position_type, loan_amount, interest_accrued, updated_at) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,NOW())",
                (pos.user_id, pos.stock_id, pos.qty, pos.avg_cost,
                 pos.position_type.value, pos.loan_amount, pos.interest_accrued),
            )
        self.conn.commit()

    def delete(self, user_id: int, stock_id: int,
               ptype: PositionType = PositionType.LONG) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "DELETE FROM positions WHERE user_id=%s AND stock_id=%s "
                "AND position_type=%s",
                (user_id, stock_id, ptype.value),
            )
        self.conn.commit()

    @staticmethod
    def _to_entity(row: dict) -> Position:
        return Position(
            user_id=row["user_id"], stock_id=row["stock_id"],
            qty=row["qty"], avg_cost=row["avg_cost"],
            position_type=PositionType(row["position_type"]),
            loan_amount=row["loan_amount"], interest_accrued=row["interest_accrued"],
            updated_at=row["updated_at"],
        )
