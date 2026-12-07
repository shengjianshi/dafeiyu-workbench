# -*- coding: utf-8 -*-
"""设备绝缘水平 + 海拔修正（Q/GDW 13001-2025）。

用法：

    from insulation import compute, bands, supported_voltages

    r = compute("110", "2500-3000")
    print(r.title)
    for row in r.matrix():
        print(row)

数据在 `insulation.tables`：内绝缘取表 3/4/5 额定值，
外绝缘取附录 D 表 D.1/D.2，按海拔段查。
"""

from .core import (
    Row,
    LevelResult,
    band_label,
    bands,
    check,
    compute,
    supported_voltages,
    um_of,
)
from .tables import (
    BAND_LABELS,
    BANDS,
    COLUMNS_4,
    COLUMNS_5,
    DEVICES,
    STANDARD,
)

__all__ = [
    "Row",
    "LevelResult",
    "BAND_LABELS",
    "BANDS",
    "COLUMNS_4",
    "COLUMNS_5",
    "DEVICES",
    "STANDARD",
    "band_label",
    "bands",
    "check",
    "compute",
    "supported_voltages",
    "um_of",
]

__version__ = "0.2.0"
