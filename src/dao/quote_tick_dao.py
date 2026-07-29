"""Intraday quote tick access."""

from datetime import date

import pymysql

from src.models import QuoteTick, LimitState


class QuoteTickDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def insert_many(self, ticks: list[QuoteTick]) -> int:
        if not ticks:
            return 0
        with self.conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO quote_ticks(stock_id, trade_date, tick_no, price, limit_state) "
                "VALUES(%s,%s,%s,%s,%s)",
                [
                    (tick.stock_id, tick.trade_date, tick.tick_no,
                     tick.price, tick.limit_state.value)
                    for tick in ticks
                ],
            )
            if cur.rowcount != len(ticks):
                raise RuntimeError("全市场 tick 写入数量与股票池不一致")
            return cur.rowcount

    def find_by_stock_date(self, stock_id: int, trade_date: date) -> list[QuoteTick]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM quote_ticks WHERE stock_id=%s AND trade_date=%s "
                "ORDER BY tick_no",
                (stock_id, trade_date),
            )
            rows = cur.fetchall()
        return [self._to_entity(row) for row in rows]

    def find_market_tick(self, trade_date: date, tick_no: int) -> list[QuoteTick]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM quote_ticks WHERE trade_date=%s AND tick_no=%s "
                "ORDER BY stock_id",
                (trade_date, tick_no),
            )
            rows = cur.fetchall()
        return [self._to_entity(row) for row in rows]

    def find_market_through_tick(
        self, trade_date: date, tick_no: int
    ) -> list[QuoteTick]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM quote_ticks WHERE trade_date=%s AND tick_no<=%s "
                "ORDER BY stock_id, tick_no",
                (trade_date, tick_no),
            )
            rows = cur.fetchall()
        return [self._to_entity(row) for row in rows]

    def latest_by_stock(self, trade_date: date) -> dict[int, QuoteTick]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT qt.* FROM quote_ticks qt JOIN ("
                "SELECT stock_id, MAX(tick_no) tick_no FROM quote_ticks "
                "WHERE trade_date=%s GROUP BY stock_id"
                ") latest ON latest.stock_id=qt.stock_id AND latest.tick_no=qt.tick_no "
                "WHERE qt.trade_date=%s",
                (trade_date, trade_date),
            )
            rows = cur.fetchall()
        return {row["stock_id"]: self._to_entity(row) for row in rows}

    def count_for_date(self, trade_date: date) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS count FROM quote_ticks WHERE trade_date=%s",
                (trade_date,),
            )
            row = cur.fetchone()
        return int(row["count"])

    def count_after_tick(self, trade_date: date, tick_no: int) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS count FROM quote_ticks "
                "WHERE trade_date=%s AND tick_no>%s",
                (trade_date, tick_no),
            )
            row = cur.fetchone()
        return int(row["count"])

    def count_through_tick(self, trade_date: date, tick_no: int) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS count FROM quote_ticks "
                "WHERE trade_date=%s AND tick_no<=%s",
                (trade_date, tick_no),
            )
            row = cur.fetchone()
        return int(row["count"])

    def delete_date(self, trade_date: date) -> int:
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM quote_ticks WHERE trade_date=%s", (trade_date,))
            return cur.rowcount

    @staticmethod
    def _to_entity(row: dict) -> QuoteTick:
        return QuoteTick(
            id=row["id"],
            stock_id=row["stock_id"],
            trade_date=row["trade_date"],
            tick_no=row["tick_no"],
            price=row["price"],
            limit_state=LimitState(row["limit_state"]),
            occurred_at=row["occurred_at"],
        )
