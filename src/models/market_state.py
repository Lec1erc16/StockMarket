"""Persisted market state DTOs."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum


class MarketPhase(str, Enum):
    PRE_OPEN = "PRE_OPEN"
    TRADING = "TRADING"
    CLOSING = "CLOSING"
    CLOSED = "CLOSED"


class MarketRunMode(str, Enum):
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"


@dataclass
class MarketState:
    id: int
    trade_date: date
    phase: MarketPhase
    run_mode: MarketRunMode
    current_tick: int
    base_seed: int
    algorithm_version: str
    generation: int
    remaining_wait_ms: int | None
    next_action_at: datetime | None
    version: int
    updated_at: datetime | None = None
