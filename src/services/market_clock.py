"""Wall and monotonic clocks used by the market scheduler."""

import time
from datetime import datetime
from typing import Protocol


class MarketClock(Protocol):
    """Clock contract used to make market scheduling deterministic in tests."""

    def wall_now(self) -> datetime:
        """Return the current wall-clock time for persisted deadlines."""

    def monotonic_ns(self) -> int:
        """Return monotonic nanoseconds for in-process waiting."""


class SystemMarketClock:
    """Production clock backed by the system wall and monotonic clocks."""

    def wall_now(self) -> datetime:
        return datetime.now()

    def monotonic_ns(self) -> int:
        return time.monotonic_ns()
