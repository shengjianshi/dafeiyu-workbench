# -*- coding: utf-8 -*-
"""净距结果 → CAD 表（净距模块专用适配）。

真正的 DXF 生成、工程字样式、AutoCAD 原生剪贴板都在仓库根目录的公用模块
``cad_export.py`` 里；这里只负责把净距 ``Result`` 转成通用的 ``CadTable``，
再调公用模块导出。

样式沿用公用样式：工程字（gbenor.shx + gbcbig.shx）、宽度 1、数据字高 350、
最小字高 300、颜色全部 ByLayer；表头行 800 高、数据行 600 高。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Sequence

from . import tables as T
from .table import build_tables

try:
    from cad_export import (
        CadTable,
        build_dxf,
        copy_tables_to_clipboard,
        layout_tables,
        native_clipboard_blob,
        write_dxf,
    )
except ImportError:                       # 独立跑 clearance_calc 时兜底找仓库根目录
    _ROOT = Path(__file__).resolve().parents[2]
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    from cad_export import (
        CadTable,
        build_dxf,
        copy_tables_to_clipboard,
        layout_tables,
        native_clipboard_blob,
        write_dxf,
    )

#: 0.4kV 表头第二行（短适用范围，避免原表长句把列撑得过宽）
_GB_HEAD_SHORT = {
    "A": "",
    "B1": "遮护",
    "B2": "无孔固定遮栏",
    "C": "至栅栏",
    "C0": "至地、楼面",
    "D": "不同时检修",
    "E": "套管至户外地面",
}


def _fmt(value) -> str:
    if value is None:
        return "/"
    return f"{value:.0f}"


def _row_label(result) -> str:
    where = "户内" if result.location == "indoor" else "户外"
    return f"{result.voltage_kv:g}kV({where})"


def _title(results, altitude_m: int) -> str:
    return f"各配电装置的最小安全净距按海拔{int(altitude_m)}m修正如下。"


def _main_table(tab) -> CadTable:
    """DL/T 主表：转置成「列 = 符号、行 = 电压(场所)」。"""
    results = tab.results
    row_defs = list(T.TABLE_ROWS)
    if any(r.voltage_kv >= 750 for r in results):
        row_defs.insert(1, T.UHV_TABLE_ROW)
    if any(r.location == "indoor" for r in results):
        row_defs.append(T.E_TABLE_ROW)

    headers = [(symbol,) for _key, symbol, _scope in row_defs]
    rows = [
        (_row_label(r), [_fmt(r.value(key)) for key, _sym, _scope in row_defs])
        for r in results
    ]
    return CadTable(
        title=_title(results, tab.altitude_m),
        headers=headers,
        rows=rows,
        scheme="dlt",
    )


def _gb_table(tab) -> CadTable:
    """0.4kV：用 GB 50053 原行项目作列，符号 + 短适用范围两行表头。"""
    results = tab.results
    row_defs = []
    for key, symbol, _scope in T.GB_ROW_ORDER:
        if not any(r.value(key) is not None for r in results):
            continue
        short = _GB_HEAD_SHORT.get(key, "")
        header = (symbol, short) if short else (symbol,)
        row_defs.append((key, header))

    headers = [header for _key, header in row_defs]
    rows = [
        (_row_label(r), [_fmt(r.value(key)) for key, _header in row_defs])
        for r in results
    ]
    return CadTable(
        title=_title(results, tab.altitude_m),
        headers=headers,
        rows=rows,
        scheme="gb",
    )


def build_cad_tables(altitude_m: int, columns: Sequence) -> List[CadTable]:
    """按当前海拔 + 勾选列生成 CAD 表（主表在前，0.4kV 表在后）。"""
    tabs = build_tables(int(altitude_m), list(columns))
    out: List[CadTable] = []
    for tab in tabs:
        if tab.scheme == "gb":
            out.append(_gb_table(tab))
        else:
            out.append(_main_table(tab))
    return out


def build_cad_dxf(altitude_m: int, columns: Sequence) -> bytes:
    """净距表 → DXF 字节（公用样式/版面）。"""
    return build_dxf(build_cad_tables(altitude_m, columns))


def write_cad_dxf(altitude_m: int, columns: Sequence,
                  path=None) -> Path:
    """净距表 → DXF 文件；不传 path 时写临时目录。"""
    return write_dxf(build_cad_tables(altitude_m, columns), path=path,
                     prefix="clearance_cad_")


def copy_cad_to_clipboard(altitude_m: int, columns: Sequence) -> Path:
    """净距表 → 临时 DXF + AutoCAD 原生剪贴板（图纸里 Ctrl+V）。"""
    return copy_tables_to_clipboard(build_cad_tables(altitude_m, columns),
                                    prefix="clearance_cad_")


# 兼容旧内部调用名
_primitives = layout_tables

__all__ = [
    "CadTable",
    "build_cad_tables",
    "build_cad_dxf",
    "write_cad_dxf",
    "copy_cad_to_clipboard",
    "native_clipboard_blob",
    "layout_tables",
]
