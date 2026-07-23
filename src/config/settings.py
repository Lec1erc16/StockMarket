"""配置加载。从环境变量与 system_config 表读取参数。"""

import os
from dataclasses import dataclass, field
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
    time_speed: int = 60            # 真实秒数 = 1 虚拟交易日
    # [v2.0 预留] v1.0 不读取
    max_leverage: Decimal = Decimal("2.0")
    margin_call_line: Decimal = Decimal("1.10")
    finance_rate: Decimal = Decimal("0.06")
    short_rate: Decimal = Decimal("0.08")


app_config = AppConfig()


def load_from_db() -> None:
    """启动时从 system_config 表覆盖默认配置（v1.0 仅读前 7 项）。"""
    from src.dao import ConfigDao, get_connection
    conn = get_connection()
    try:
        cfg = ConfigDao(conn)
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
                setattr(app_config, attr, Decimal(val))
            else:
                setattr(app_config, attr, int(val))
        speed = cfg.get("time_speed")
        if speed:
            app_config.time_speed = int(speed)
    except Exception:
        # 配置表可能尚未初始化（建库前），保留默认值
        pass
    finally:
        conn.close()
