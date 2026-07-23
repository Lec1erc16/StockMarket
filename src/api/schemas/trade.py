"""Trading and account API schemas."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class OrderIn(BaseModel):
    stock_id: int = Field(gt=0)
    direction: Literal["BUY", "SELL"]
    qty: int = Field(gt=0, description="股数，必须为100的整数倍")

    @field_validator("qty")
    @classmethod
    def validate_lot_size(cls, value: int) -> int:
        if value % 100 != 0:
            raise ValueError("数量必须为100的整数倍")
        return value


class OrderOut(BaseModel):
    order_id: int
    net_amount: Decimal
    fee: Decimal
    total_assets: Decimal


class PositionOut(BaseModel):
    stock_id: int
    code: str
    name: str
    qty: int
    avg_cost: Decimal
    current_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    position_type: str


class AssetOut(BaseModel):
    cash: Decimal
    total_assets: Decimal
    total_liabilities: Decimal
    net_assets: Decimal
    margin_ratio: Decimal | None
    roi: Decimal
