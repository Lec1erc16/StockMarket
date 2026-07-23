"""CashAccountPolicy / AssetCalculator 扩展点契约测试。

不依赖数据库：用桩对象替换 AssetCalculator 的数据库访问。
"""

from decimal import Decimal
from unittest.mock import patch

from src.services import AssetCalculator, CashAccountPolicy, get_liquidation_policy
from src.models import User, UserRole, UserStatus


class StubAssetCalculator(AssetCalculator):
    """桩：跳过数据库，直接返回固定值。"""
    def __init__(self, cash, pos_value, liab=Decimal(0), init=Decimal(1000000),
                 threshold=Decimal("0.50")) -> None:
        super().__init__(conn=object())  # 不打开真实连接
        self._cash = cash
        self._pos = pos_value
        self._liab = liab
        self._init = init
        self._thr = threshold

    def cash(self, user_id): return self._cash
    def position_value(self, user_id): return self._pos
    def total_liabilities(self, user_id): return self._liab
    def init_cash(self): return self._init
    def threshold(self): return self._thr


def test_asset_calc_liabilities_zero_v1():
    calc = StubAssetCalculator(cash=Decimal(500000), pos_value=Decimal(300000))
    assert calc.total_assets(1) == Decimal(800000)
    assert calc.total_liabilities(1) == Decimal(0)
    assert calc.net_assets(1) == Decimal(800000)
    assert calc.margin_ratio(1) is None  # 负债为0 → None


def test_cash_policy_bankruptcy_below_threshold():
    calc = StubAssetCalculator(cash=Decimal(100000), pos_value=Decimal(300000))
    policy = CashAccountPolicy(calc)
    # 总资产 400000 < 1000000×50% = 500000 → 破产
    assert policy.check_bankruptcy(1) is True


def test_cash_policy_no_bankruptcy_above_threshold():
    calc = StubAssetCalculator(cash=Decimal(300000), pos_value=Decimal(300000))
    policy = CashAccountPolicy(calc)
    # 总资产 600000 > 500000 → 不破产
    assert policy.check_bankruptcy(1) is False


def test_factory_returns_cash_policy_v1():
    user = User(id=1, username="u", pwd_hash="", salt="",
                role=UserRole.USER, cash=Decimal(1000000),
                margin_enabled=False)
    policy = get_liquidation_policy(user, StubAssetCalculator(Decimal(0), Decimal(0)))
    assert isinstance(policy, CashAccountPolicy)


def test_factory_returns_margin_policy_when_enabled():
    user = User(id=1, username="u", pwd_hash="", salt="",
                role=UserRole.USER, cash=Decimal(1000000),
                margin_enabled=True)
    policy = get_liquidation_policy(user, StubAssetCalculator(Decimal(0), Decimal(0)))
    assert type(policy).__name__ == "MarginAccountPolicy"
