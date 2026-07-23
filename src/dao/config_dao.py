"""系统配置数据访问。v1.0 仅读前 6 项，v2.0 键已写入但暂不读取。"""

from typing import Optional
import pymysql


class ConfigDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def get(self, key: str) -> Optional[str]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT `value` FROM system_config WHERE `key`=%s", (key,))
            row = cur.fetchone()
        return row["value"] if row else None

    def get_decimal(self, key: str):
        from decimal import Decimal
        v = self.get(key)
        return Decimal(v) if v else None

    def set(self, key: str, value: str, updated_by: Optional[int] = None) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO system_config(`key`,`value`,`updated_by`) VALUES(%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE `value`=VALUES(`value`), "
                "`updated_by`=VALUES(`updated_by`), updated_at=NOW()",
                (key, value, updated_by),
            )
        self.conn.commit()

    def all(self) -> dict[str, str]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT `key`,`value` FROM system_config")
            rows = cur.fetchall()
        return {r["key"]: r["value"] for r in rows}
