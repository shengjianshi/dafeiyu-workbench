# -*- coding: utf-8 -*-
"""设备绝缘水平 + 海拔修正（GB 311.1-2012）。

用法：

    from insulation import compute, supported_voltages

    r = compute("110", altitude_m=3000)
    print(r.title)
    for row in r.matrix():
        print(row)

数据在 `insulation.tables.LEVELS`，当前为空（等表样），
`compute()` 遇到空数据会返回空表并在 warnings 里说明，不会编数值。
"""

from .core import (
    Item,
    LevelResult,
    check,
    compute,
    correct_kv,
    supported_voltages,
    um_of,
)
from .tables import STANDARD, LevelRow

__all__ = [
    "Item",
    "LevelResult",
    "LevelRow",
    "STANDARD",
    "check",
    "compute",
    "correct_kv",
    "supported_voltages",
    "um_of",
]

__version__ = "0.1.0"
