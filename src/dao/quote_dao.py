"""行情数据访问。"""

from datetime import date
import pymysql

from src.models import Quote, QuoteStatus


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
        return cur.lastrowid

    def create_open(self, stock_id: int, trade_date: date, open_price) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO quotes(stock_id, trade_date, open, high, low, close, "
                "volume, tick_count, status) VALUES(%s,%s,%s,%s,%s,%s,0,0,'OPEN')",
                (stock_id, trade_date, open_price, open_price, open_price, open_price),
            )
            return cur.lastrowid

    def update_from_tick(
        self, stock_id: int, trade_date: date, price, tick_no: int
    ) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE quotes SET high=GREATEST(high,%s), low=LEAST(low,%s), "
                "close=%s, tick_count=%s WHERE stock_id=%s AND trade_date=%s "
                "AND status='OPEN'",
                (price, price, price, tick_no, stock_id, trade_date),
            )
            if cur.rowcount != 1:
                raise RuntimeError(f"股票 {stock_id} 的当日日线不存在或已收盘")

    def close_day(self, trade_date: date) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE quotes SET status='CLOSED', closed_at=NOW(6) "
                "WHERE trade_date=%s AND status='OPEN' AND tick_count=10",
                (trade_date,),
            )
            return cur.rowcount

    def delete_open_date(self, trade_date: date) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "DELETE FROM quotes WHERE trade_date=%s AND status='OPEN'",
                (trade_date,),
            )
            return cur.rowcount

    def count_by_date(self, trade_date: date, status: QuoteStatus | None = None) -> int:
        sql = "SELECT COUNT(*) AS count FROM quotes WHERE trade_date=%s"
        params: tuple = (trade_date,)
        if status is not None:
            sql += " AND status=%s"
            params = (trade_date, status.value)
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
        return int(row["count"])

    def find_by_date(self, trade_date: date) -> list[Quote]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM quotes WHERE trade_date=%s ORDER BY stock_id",
                (trade_date,),
            )
            rows = cur.fetchall()
        return [self._to_entity(row) for row in rows]

    def find_previous_close(self, stock_id: int, trade_date: date):
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT close FROM quotes WHERE stock_id=%s AND trade_date<%s "
                "AND status='CLOSED' ORDER BY trade_date DESC LIMIT 1",
                (stock_id, trade_date),
            )
            row = cur.fetchone()
        return row["close"] if row else None

    def latest_date(self) -> date | None:
        with self.conn.cursor() as cur:
            cur.execute("SELECT MAX(trade_date) AS d FROM quotes")
            row = cur.fetchone()
        return row["d"]

    def latest_date_before(self, trade_date: date) -> date | None:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT MAX(trade_date) AS d FROM quotes WHERE trade_date<%s",
                (trade_date,),
            )
            row = cur.fetchone()
        return row["d"]

    def find_history(self, stock_id: int, limit: int = 30) -> list[Quote]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM quotes WHERE stock_id=%s AND status='CLOSED' "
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
            tick_count=row.get("tick_count", 10),
            status=QuoteStatus(row.get("status", "CLOSED")),
            opened_at=row.get("opened_at"),
            closed_at=row.get("closed_at"),
            updated_at=row.get("updated_at"),
        )
