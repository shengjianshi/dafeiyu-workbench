# -*- coding: utf-8 -*-
"""配电装置最小安全净距 + 海拔修正（DL/T 5352-2018、GB 50053-2013）。

两种用法：

1) 单点算：给电压、海拔、屋内/屋外，拿回一组带依据的净距
       r = compute("110J", 3000)
       r.value("C")

2) 出表：给海拔和若干列，拿回"修正后安全净距"表（格式同 表 7.3）
       tabs = build_tables(3000, ["110J", "35", "35户内"])
       print(tabs[0])

口径：3~20kV 与 35~500kV 都用 DL/T 5352 的 A1/A2/B1/B2/C/D 记号
（3~20kV 的基准值与 GB 50053 表 4.2.1 在 1000m 处相同，海拔按 1%/100m 修正）；
0.4kV 用 GB 50053 表 4.2.1 的原行项目，单独成表。
"""

from .core import (
    Item,
    Result,
    compute,
    compute_indoor,
    compute_outdoor,
    explain,
    supported_voltages,
)
from .table import Column, Table, build_tables, parse_column
from .cad import (
    CadTable,
    build_cad_dxf,
    build_cad_tables,
    copy_cad_to_clipboard,
    write_cad_dxf,
)

__all__ = [
    "Item",
    "Result",
    "Column",
    "Table",
    "CadTable",
    "compute",
    "compute_indoor",
    "compute_outdoor",
    "build_tables",
    "build_cad_tables",
    "build_cad_dxf",
    "write_cad_dxf",
    "copy_cad_to_clipboard",
    "parse_column",
    "explain",
    "supported_voltages",
    "tables",
]

__version__ = "0.2.0"
