"""行情数据访问。"""

from datetime import date
import pymysql

from src.models import Quote


class QuoteDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def insert(self, stock_id: int, trade_date: date, o, h, l, c, volume=0) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO quotes(stock_id, trade_date, open, high, low, close, volume, "
                "tick_count, status, closed_at) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,10,'CLOSED',NOW(6))",
                (stock_id, trade_date, o, h, l, c, volume),
            )
        self.conn.commit()
        return cur.lastrowid

    def latest_date(self) -> date | None:
        with self.conn.cursor() as cur:
            cur.execute("SELECT MAX(trade_date) AS d FROM quotes")
            row = cur.fetchone()
        return row["d"]

    def find_history(self, stock_id: int, limit: int = 30) -> list[Quote]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM quotes WHERE stock_id=%s "
                "ORDER BY trade_date DESC LIMIT %s",
                (stock_id, limit),
            )
            rows = cur.fetchall()
        return [self._to_entity(r) for r in rows]

    @staticmethod
    def _to_entity(row: dict) -> Quote:
        return Quote(
            id=row["id"], stock_id=row["stock_id"],
            trade_date=row["trade_date"], open=row["open"],
            high=row["high"], low=row["low"], close=row["close"],
            volume=row["volume"],
        )
