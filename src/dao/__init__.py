"""数据访问层（DAO）。仓储模式，对 services 层屏蔽 SQL 细节。"""

from .base import get_connection
from .user_dao import UserDao
from .stock_dao import StockDao
from .quote_dao import QuoteDao
from .position_dao import PositionDao
from .order_dao import OrderDao
from .trade_log_dao import TradeLogDao
from .liquidation_dao import LiquidationDao
from .config_dao import ConfigDao
from .market_state_dao import MarketStateDao
from .quote_tick_dao import QuoteTickDao

__all__ = [
    "get_connection",
    "UserDao", "StockDao", "QuoteDao", "PositionDao",
    "OrderDao", "TradeLogDao", "LiquidationDao", "ConfigDao",
    "MarketStateDao", "QuoteTickDao",
]
