"""金额计算工具：全项目金额一律走 Decimal，禁止 float 参与加减。

历史问题：金额列曾是 double，20.1 - 19.9 得到 0.200000000000003，
对账、导出、CPS 结算口径全部失真。数据库列已统一改为 NUMERIC(12,2)，
本模块保证 Python 侧运算也是精确十进制。
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def D(value) -> Decimal:
    """任意输入（None / float / str / Decimal）→ Decimal，不做舍入。

    float 必须先经 str 转换，否则 Decimal(0.1) 会带出二进制尾数。
    """
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    return Decimal(str(value))


def q2(value) -> Decimal:
    """四舍五入到分，用于入库与对外输出。"""
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(value) -> str:
    """金额展示文本，固定两位小数。"""
    return f"{q2(value):.2f}"


def to_float(value) -> float:
    """仅用于 JSON 输出（前端需要 number 而不是字符串）。"""
    return float(q2(value))
