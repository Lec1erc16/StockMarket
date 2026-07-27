"""Persisted market state access."""

from datetime import date, datetime

import pymysql

from src.models import MarketPhase, MarketRunMode, MarketState


class MarketStateDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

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
