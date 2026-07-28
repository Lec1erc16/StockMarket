"""Persisted market state access."""

import hashlib
from datetime import date, datetime

import pymysql

from src.models import MarketPhase, MarketRunMode, MarketState


class MarketStateDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def lock_name(self, purpose: str) -> str:
        """Return a server-wide named lock scoped to the current database."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT DATABASE() AS database_name, "
                "@@lower_case_table_names AS lower_case_table_names"
            )
            row = cur.fetchone()
        database_name = row["database_name"] if row else None
        if not database_name:
            raise RuntimeError("当前连接未选择数据库，无法创建行情锁命名空间")
        if int(row["lower_case_table_names"]) != 0:
            database_name = str(database_name).casefold()
        namespace = hashlib.sha256(
            str(database_name).encode("utf-8")
        ).hexdigest()[:16]
        return f"stockmarket:{namespace}:{purpose}"

    def get(self, for_update: bool = False) -> MarketState:
        sql = "SELECT * FROM market_state WHERE id=1"
        if for_update:
            sql += " FOR UPDATE"
        with self.conn.cursor() as cur:
            cur.execute(sql)
            row = cur.fetchone()
        if not row:
            raise RuntimeError("market_state 单例行不存在，请重新执行数据库初始化脚本")
        return self._to_entity(row)

    def market_leader_owner(self) -> int | None:
        """Return the connection ID that currently owns the market leader lock."""
        lock_name = self.lock_name("engine")
        with self.conn.cursor() as cur:
            cur.execute("SELECT IS_USED_LOCK(%s) AS owner", (lock_name,))
            row = cur.fetchone()
        return int(row["owner"]) if row and row["owner"] is not None else None

    def market_ready_owner(self) -> int | None:
        """Return the connection ID of the recovered, trade-ready market worker."""
        lock_name = self.lock_name("ready")
        with self.conn.cursor() as cur:
            cur.execute("SELECT IS_USED_LOCK(%s) AS owner", (lock_name,))
            row = cur.fetchone()
        return int(row["owner"]) if row and row["owner"] is not None else None

    def market_authority_owners(self) -> tuple[int | None, int | None]:
        """Return leader and ready lock owners from one database snapshot."""
        leader_lock = self.lock_name("engine")
        ready_lock = self.lock_name("ready")
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT IS_USED_LOCK(%s) AS leader_owner, "
                "IS_USED_LOCK(%s) AS ready_owner",
                (leader_lock, ready_lock),
            )
            row = cur.fetchone()
        leader = row["leader_owner"] if row else None
        ready = row["ready_owner"] if row else None
        return (
            int(leader) if leader is not None else None,
            int(ready) if ready is not None else None,
        )

    def acquire_market_write_guard(self, timeout_seconds: int = 5) -> bool:
        """Acquire the cross-connection fence for market and trade writes."""
        lock_name = self.lock_name("write")
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT GET_LOCK(%s, %s) AS acquired",
                (lock_name, timeout_seconds),
            )
            row = cur.fetchone()
        return bool(row and row["acquired"] == 1)

    def release_market_write_guard(self) -> None:
        """Release the market write fence owned by this DAO connection."""
        lock_name = self.lock_name("write")
        with self.conn.cursor() as cur:
            cur.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))

    def update(
        self,
        *,
        trade_date: date,
        phase: MarketPhase,
        run_mode: MarketRunMode,
        current_tick: int,
        generation: int,
        remaining_wait_ms: int | None,
        next_action_at: datetime | None,
        version: int,
    ) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE market_state SET trade_date=%s, phase=%s, run_mode=%s, "
                "current_tick=%s, generation=%s, remaining_wait_ms=%s, "
                "next_action_at=%s, version=%s WHERE id=1",
                (
                    trade_date,
                    phase.value,
                    run_mode.value,
                    current_tick,
                    generation,
                    remaining_wait_ms,
                    next_action_at,
                    version,
                ),
            )
            if cur.rowcount != 1:
                raise RuntimeError("market_state 单例行更新失败")

    @staticmethod
    def _to_entity(row: dict) -> MarketState:
        return MarketState(
            id=row["id"],
            trade_date=row["trade_date"],
            phase=MarketPhase(row["phase"]),
            run_mode=MarketRunMode(row["run_mode"]),
            current_tick=row["current_tick"],
            base_seed=row["base_seed"],
            algorithm_version=row["algorithm_version"],
            generation=row["generation"],
            remaining_wait_ms=row["remaining_wait_ms"],
            next_action_at=row["next_action_at"],
            version=row["version"],
            updated_at=row["updated_at"],
        )
