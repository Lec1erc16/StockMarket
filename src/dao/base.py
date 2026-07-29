"""数据库连接工厂。连接参数从 config 读取。"""

from typing import Any
import pymysql

from src.config.settings import db_config

_pool: Any = None  # 预留连接池接入点


def get_connection() -> pymysql.connections.Connection:
    """获取一个 MySQL 连接。调用方需自行 commit/close 或用上下文。"""
    return pymysql.connect(
        host=db_config.host,
        port=db_config.port,
        user=db_config.user,
        password=db_config.password,
        database=db_config.database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        connect_timeout=3,
        read_timeout=10,
        write_timeout=10,
    )


class DbSession:
    """事务上下文：with DbSession() as session: session.dao... ; 自动 commit/rollback。"""

    def __init__(self) -> None:
        self.conn = get_connection()

    def __enter__(self) -> "DbSession":
        self.conn.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is None:
            self.conn.commit()
        else:
            self.conn.rollback()
        self.conn.close()
