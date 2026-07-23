"""破产清算记录数据访问。"""

import pymysql


class LiquidationDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def insert(self, user_id: int, total_assets, threshold, cash_before,
               reason: str) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO liquidations(user_id, total_assets, threshold, "
                "cash_before, reason) VALUES(%s,%s,%s,%s,%s)",
                (user_id, total_assets, threshold, cash_before, reason),
            )
        self.conn.commit()
        return cur.lastrowid

    def list_by_user(self, user_id: int) -> list[dict]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM liquidations WHERE user_id=%s ORDER BY created_at DESC",
                        (user_id,))
            return list(cur.fetchall())
