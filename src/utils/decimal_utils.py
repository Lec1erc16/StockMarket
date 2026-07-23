"""金额工具：统一 Decimal 处理，禁止 float 参与资金运算。"""

from decimal import Decimal, ROUND_HALF_UP


def round_money(value, places: int = 2) -> Decimal:
    """按分/元四舍五入。"""
    quant = Decimal(10) ** -places
    return Decimal(value).quantize(quant, rounding=ROUND_HALF_UP)
