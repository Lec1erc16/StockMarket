"""交易服务：买卖校验 + 成交 + 流水。"""

from dataclasses import dataclass, field
from decimal import Decimal
import logging

import src.dao as dao
from src.models import (
    Order, OrderDirection, OrderStatus, Position, PositionType, TradeType,
    UserStatus, MarketPhase, MarketRunMode,
)
from src.config.settings import app_config
from .fee_calculator import FeeCalculator
from .asset_calculator import AssetCalculator


@dataclass
class TradeCommand:
    direction: OrderDirection
    stock_id: int
    qty: int
    trade_type: TradeType = TradeType.CASH   # v1.0 恒 CASH；[v2.0] 扩展 FINANCE/SHORT
    price: Decimal = Decimal(0)             # 0 表示按当前价成交


@dataclass
class ValidationError(Exception):
    field: str
    message: str


@dataclass
class TradeResult:
    success: bool
    order_id: int = 0
    net_amount: Decimal = Decimal(0)
    fee: Decimal = Decimal(0)
    total_assets: Decimal = Decimal(0)
    errors: list = field(default_factory=list)


class TradeService:
    def __init__(self, conn=None) -> None:
        self._conn = conn
        self._owns = conn is not None
        self._logger = logging.getLogger(__name__)

    def _get_conn(self):
        return self._conn if self._owns else dao.get_connection()

    def validate(self, user_id: int, cmd: TradeCommand) -> list[str]:
        errors: list[str] = []
        conn = self._get_conn()
        try:
            user = dao.UserDao(conn).find_by_id(user_id)
            if not user:
                errors.append("用户不存在")
                return errors
            if not user.can_trade:
                errors.append("账户不可交易（已破产/已注销）")
            stock = dao.StockDao(conn).find_by_id(cmd.stock_id)
            if not stock:
                errors.append("股票不存在")
                return errors
            if cmd.qty <= 0 or cmd.qty % 100 != 0:
                errors.append("数量必须为 100 的正整数倍")
            price = cmd.price if cmd.price > 0 else stock.current_price
            amount = price * cmd.qty
            if cmd.direction is OrderDirection.BUY:
                fee = FeeCalculator.total(amount, is_sell=False)
                if user.cash < amount + fee:
                    errors.append("余额不足")
                limit = stock.limit_up(app_config.daily_limit)
                if price >= limit:
                    errors.append(f"已达涨停价 {limit}，无法买入")
            else:  # SELL
                pos = dao.PositionDao(conn).find(user_id, cmd.stock_id, PositionType.LONG)
                if not pos or pos.qty < cmd.qty:
                    errors.append("持仓不足")
                limit = stock.limit_down(app_config.daily_limit)
                if price <= limit:
                    errors.append(f"已达跌停价 {limit}，无法卖出")
            return errors
        finally:
            if not self._owns:
                conn.close()

    def execute_trade(self, user_id: int, cmd: TradeCommand) -> TradeResult:
        conn = self._get_conn()
        state_dao = dao.MarketStateDao(conn)
        guard_acquired = False
        transaction_finalized = False
        try:
            guard_acquired = state_dao.acquire_market_write_guard()
            if not guard_acquired:
                return TradeResult(success=False, errors=["行情繁忙，请稍后重试"])
            if cmd.trade_type is not TradeType.CASH:
                return TradeResult(success=False, errors=["v1.0 仅支持 CASH 交易"])
            market_state = state_dao.get(for_update=True)
            leader_owner, ready_owner = (
                state_dao.market_authority_owners()
            )
            if leader_owner is None or ready_owner != leader_owner:
                return TradeResult(success=False, errors=["行情服务不可用，暂不能交易"])
            if (
                market_state.phase is not MarketPhase.TRADING
                or market_state.run_mode is not MarketRunMode.RUNNING
            ):
                return TradeResult(success=False, errors=["当前不在交易时段"])
            errors = self.validate(user_id, cmd)
            if errors:
                return TradeResult(success=False, errors=errors)
            udao = dao.UserDao(conn)
            sdao = dao.StockDao(conn)
            pdao = dao.PositionDao(conn)
            tdao = dao.TradeLogDao(conn)

            user = udao.find_by_id(user_id)
            stock = sdao.find_by_id(cmd.stock_id)
            price = cmd.price if cmd.price > 0 else stock.current_price
            amount = price * cmd.qty
            is_sell = cmd.direction is OrderDirection.SELL
            fee = FeeCalculator.total(amount, is_sell=is_sell)
            net = (amount - fee) if is_sell else -(amount + fee)

            new_cash = Decimal(user.cash) + net
            udao.update_cash(user_id, new_cash)

            pos = pdao.find(user_id, cmd.stock_id, PositionType.LONG)
            if is_sell:
                new_qty = pos.qty - cmd.qty
                if new_qty == 0:
                    pdao.delete(user_id, cmd.stock_id, PositionType.LONG)
                else:
                    pdao.upsert(Position(user_id, cmd.stock_id, new_qty, pos.avg_cost))
            else:
                if pos:
                    total_cost = pos.avg_cost * pos.qty + amount
                    new_qty = pos.qty + cmd.qty
                    pdao.upsert(Position(user_id, cmd.stock_id, new_qty, total_cost / new_qty))
                else:
                    pdao.upsert(Position(user_id, cmd.stock_id, cmd.qty, price))

            order = Order(
                id=0, user_id=user_id, stock_id=cmd.stock_id,
                direction=cmd.direction, trade_type=cmd.trade_type,
                price=price, qty=cmd.qty, fee=fee, net_amount=net,
                status=OrderStatus.FILLED,
                trade_date=market_state.trade_date,
                tick_no=market_state.current_tick,
            )
            oid = dao.OrderDao(conn).create(order)

            total_assets = AssetCalculator(conn).total_assets(user_id)
            from src.models import TradeLog
            tdao.insert(TradeLog(
                id=0, user_id=user_id, stock_id=cmd.stock_id,
                direction=cmd.direction.value, trade_type=cmd.trade_type,
                price=price, qty=cmd.qty, fee=fee, net_amount=net,
                total_assets=total_assets, total_liabilities=Decimal(0),
                trade_date=market_state.trade_date,
                tick_no=market_state.current_tick,
            ))
            final_owners = state_dao.market_authority_owners()
            if final_owners != (leader_owner, ready_owner):
                conn.rollback()
                transaction_finalized = True
                return TradeResult(success=False, errors=["行情服务已切换，请重新下单"])
            conn.commit()
            transaction_finalized = True
            return TradeResult(
                success=True,
                order_id=oid,
                net_amount=net,
                fee=fee,
                total_assets=total_assets,
            )
        except Exception:
            try:
                conn.rollback()
            except Exception:
                self._logger.debug("回滚交易失败，连接可能已关闭", exc_info=True)
            transaction_finalized = True
            raise
        finally:
            if guard_acquired:
                if not transaction_finalized:
                    try:
                        conn.rollback()
                    except Exception:
                        self._logger.debug(
                            "回滚未完成交易失败，连接可能已关闭", exc_info=True
                        )
                try:
                    state_dao.release_market_write_guard()
                except Exception:
                    self._logger.warning(
                        "释放行情写入栅栏失败，连接关闭后由 MySQL 回收"
                    )
            if not self._owns:
                try:
                    conn.close()
                except Exception:
                    pass
