"""业务逻辑层。分层架构核心：账户/交易/行情/资产/清算/导出。

v2.0 扩展点已在此层预留，详见各模块中的 [v2.0] 注释与 AssetCalculator /
LiquidationPolicy 的契约定义。
"""

from .auth_service import AuthService
from .market_engine import MarketEngine
from .market_clock import MarketClock, SystemMarketClock
from .trade_service import TradeService, TradeCommand, TradeResult, ValidationError
from .asset_calculator import AssetCalculator
from .liquidation_policy import (
    LiquidationPolicy, CashAccountPolicy,
    get_liquidation_policy,
)
from .fee_calculator import FeeCalculator
from .close_hooks import hook_interest_accrual, hook_margin_call
from .export_service import ExportService
from .market_close_service import process_market_close
from .three_factor_model import ThreeFactorPriceModel

__all__ = [
    "AuthService", "MarketEngine", "MarketClock", "SystemMarketClock",
    "TradeService", "TradeCommand",
    "TradeResult", "ValidationError", "AssetCalculator",
    "LiquidationPolicy", "CashAccountPolicy", "get_liquidation_policy",
    "FeeCalculator", "hook_interest_accrual", "hook_margin_call",
    "ExportService", "process_market_close", "ThreeFactorPriceModel",
]
