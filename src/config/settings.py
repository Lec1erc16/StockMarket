"""配置加载。从环境变量与 system_config 表读取参数。"""

import os
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv


# Load local development values without overriding variables injected by the OS.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)


@dataclass
class DbConfig:
    host: str = os.getenv("STOCKMARKET_DB_HOST", "127.0.0.1")
    port: int = int(os.getenv("STOCKMARKET_DB_PORT", "3306"))
    user: str = os.getenv("STOCKMARKET_DB_USER", "root")
    password: str = os.getenv("STOCKMARKET_DB_PASSWORD", "")
    database: str = os.getenv("STOCKMARKET_DB_NAME", "stockmarket")


db_config = DbConfig()


@dataclass
class JwtConfig:
    secret: str = os.getenv("STOCKMARKET_JWT_SECRET", "")
    algorithm: str = "HS256"
    expire_hours: int = int(os.getenv("STOCKMARKET_JWT_EXPIRE_HOURS", "2"))


jwt_config = JwtConfig()


def validate_runtime_config() -> None:
    """Validate secrets that must be supplied by the deployment environment."""
    if not jwt_config.secret:
        raise RuntimeError("必须设置环境变量 STOCKMARKET_JWT_SECRET")
    if len(jwt_config.secret.encode("utf-8")) < 32:
        raise RuntimeError("STOCKMARKET_JWT_SECRET 必须至少包含 32 字节")


@dataclass
class WebConfig:
    # 开发期放开跨域；生产由 Nginx 同源代理
    cors_origins: list[str] = field(
        default_factory=lambda: [
            origin.strip()
            for origin in os.getenv("STOCKMARKET_CORS_ORIGINS", "*").split(",")
            if origin.strip()
        ]
    )
    host: str = os.getenv("STOCKMARKET_WEB_HOST", "0.0.0.0")
    port: int = int(os.getenv("STOCKMARKET_WEB_PORT", "8000"))


web_config = WebConfig()


@dataclass
class AppConfig:
    # v1.0
    init_cash: Decimal = Decimal("1000000")
    bankrupt_threshold: Decimal = Decimal("0.50")
    commission_rate: Decimal = Decimal("0.0003")
    commission_min: Decimal = Decimal("5")
    stamp_duty: Decimal = Decimal("0.0005")
    daily_limit: Decimal = Decimal("0.10")
    market_start_date: date = date(2026, 7, 20)
    market_session_seconds: int = 300
    market_tick_seconds: int = 30
    market_ticks_per_day: int = 10
    market_close_seconds: int = 60
    market_weekend_extra_seconds: int = 120
    market_base_seed: int = 20260720
    market_factor_weight: Decimal = Decimal("0.50")
    industry_factor_weight: Decimal = Decimal("0.25")
    stock_factor_weight: Decimal = Decimal("0.25")
    trading_days_per_year: int = 252
    # [v2.0 预留] v1.0 不读取
    max_leverage: Decimal = Decimal("2.0")
    margin_call_line: Decimal = Decimal("1.10")
    finance_rate: Decimal = Decimal("0.06")
    short_rate: Decimal = Decimal("0.08")


app_config = AppConfig()


def load_from_db() -> None:
    """Load and validate v1.1 configuration from the database."""
    from src.dao import ConfigDao, get_connection
    conn = get_connection()
    try:
        cfg = ConfigDao(conn)
        updates: dict[str, object] = {}
        mapping = {
            "init_cash": "init_cash",
            "bankrupt_threshold": "bankrupt_threshold",
            "commission_rate": "commission_rate",
            "commission_min": "commission_min",
            "stamp_duty": "stamp_duty",
            "daily_limit": "daily_limit",
        }
        for attr, key in mapping.items():
            val = cfg.get(key)
            if val is None:
                continue
            current = getattr(app_config, attr)
            if isinstance(current, Decimal):
                updates[attr] = Decimal(val)
            else:
                updates[attr] = int(val)
        decimal_mapping = {
            "market_factor_weight": "market_factor_weight",
            "industry_factor_weight": "industry_factor_weight",
            "stock_factor_weight": "stock_factor_weight",
        }
        for attr, key in decimal_mapping.items():
            value = cfg.get(key)
            if value is not None:
                updates[attr] = Decimal(value)

        int_mapping = {
            "market_session_seconds": "market_session_seconds",
            "market_tick_seconds": "market_tick_seconds",
            "market_ticks_per_day": "market_ticks_per_day",
            "market_close_seconds": "market_close_seconds",
            "market_weekend_extra_seconds": "market_weekend_extra_seconds",
            "market_base_seed": "market_base_seed",
            "trading_days_per_year": "trading_days_per_year",
        }
        for attr, key in int_mapping.items():
            value = cfg.get(key)
            if value is not None:
                updates[attr] = int(value)

        start_date = cfg.get("market_start_date")
        if start_date:
            updates["market_start_date"] = date.fromisoformat(start_date)

        ticks_per_day = int(
            updates.get("market_ticks_per_day", app_config.market_ticks_per_day)
        )
        tick_seconds = int(
            updates.get("market_tick_seconds", app_config.market_tick_seconds)
        )
        session_seconds = int(
            updates.get("market_session_seconds", app_config.market_session_seconds)
        )
        if ticks_per_day != 10:
            raise ValueError("v1.1 固定每天 10 个价格 tick")
        if tick_seconds <= 0 or session_seconds <= 0:
            raise ValueError("行情 tick 和交易日时长必须为正数")
        if session_seconds != tick_seconds * ticks_per_day:
            raise ValueError("market_session_seconds 必须等于 tick 秒数乘每日 tick 数")
        close_seconds = int(
            updates.get("market_close_seconds", app_config.market_close_seconds)
        )
        weekend_extra_seconds = int(
            updates.get(
                "market_weekend_extra_seconds",
                app_config.market_weekend_extra_seconds,
            )
        )
        trading_days = int(
            updates.get("trading_days_per_year", app_config.trading_days_per_year)
        )
        if close_seconds < 0 or weekend_extra_seconds < 0:
            raise ValueError("收盘和周末额外等待时间不能为负数")
        if trading_days <= 0:
            raise ValueError("每年交易日数必须为正数")
        factor_values = (
            Decimal(updates.get("market_factor_weight", app_config.market_factor_weight)),
            Decimal(
                updates.get(
                    "industry_factor_weight", app_config.industry_factor_weight
                )
            ),
            Decimal(updates.get("stock_factor_weight", app_config.stock_factor_weight)),
        )
        if any(value < 0 for value in factor_values):
            raise ValueError("三因子方差权重不能为负数")
        factor_total = sum(
            factor_values,
            Decimal(0),
        )
        if factor_total != Decimal(1):
            raise ValueError("三因子方差权重之和必须为 1")
        for attr, value in updates.items():
            setattr(app_config, attr, value)
    finally:
        conn.close()
