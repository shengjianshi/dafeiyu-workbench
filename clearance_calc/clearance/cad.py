# -*- coding: utf-8 -*-
"""净距结果 → AutoCAD：生成 DXF 临时文件，按 AutoCAD 的原生剪贴板格式放进剪贴板。

用法：在净距页点「导出到CAD」，然后回到 AutoCAD **在图纸里直接 Ctrl+V**：

- 剪贴板里放的是 ``AutoCAD.r22`` 原生格式（内容是一个临时 DXF 文件的路径），
  和从 AutoCAD 里复制图元用的是同一条通道，所以 Ctrl+V 不需要命令行；
- AutoCAD 会显示预览并提示「指定插入点」，点一下就把线 + 文字放下来；
- 生成的是原生 LINE / TEXT，可编辑、可改层改色，不是 OLE 图片。

样式照设计人要求：

    各配电装置的最小安全净距按海拔3000m修正如下。
    ┌──────────────┬────┬────┬────┬────┬────┬────┐
    │＼ 净距(mm)   │ A1 │ A2 │ B1 │ B2 │ C  │ D  │
    │  ＼          │    │    │    │    │    │    │
    │电压(kV) ＼   │    │    │    │    │    │    │
    │              ├────┼────┼────┼────┼────┼────┤
    │ 35kV(户外)   │470 │470 │1220│570 │2970│2470│
    └──────────────┴────┴────┴────┴────┴────┴────┘

- 多个电压等级 / 户内户外合并成一张多行大表（一行一个「电压(场所)」）；
- 0.4kV 用 GB 50053 原行项目，另起一张同样样式的表；
- 数据字高 350、宽度因子 1；最小字高 300；
- 文字用国标工程字（``gbenor.shx`` + 大字体 ``gbcbig.shx``，样式 ``JJB_TXT``）；
- 颜色全部 ByLayer（DXF 颜色号 256），放在 0 层。
"""

from __future__ import annotations

import ctypes
import os
import sys
import tempfile
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from . import tables as T
from .table import build_tables

# ---------------------------------------------------------------------------
# 版面尺寸（绘图单位）
# ---------------------------------------------------------------------------
TEXT_H = 350.0          # 数据/单元格文字高度（主人要 350）
TITLE_H = 400.0         # 标题文字高度
SMALL_H = 300.0         # 最小文字高度（0.4kV 表头第二行），不低于 300
DIAG_H = 300.0          # 斜线表头里两行字，取最小高度 300
HEADER_H = 800.0        # 第一行（表头行）高度，保持不变
ROW_H = 600.0           # 其余数据行高度（字体大小不变）
TITLE_GAP = 350.0       # 标题基线到表顶线的距离
TABLE_GAP = 650.0       # 上一张表底线到下一张标题顶的距离
PAD_X = 0.95 * TEXT_H   # 单元格左右留白（总留白）
FIRST_COL_MIN = 8.0 * TEXT_H   # 第一列再拉宽一点
MIN_DATA_W = 2.6 * TEXT_H

STYLE_NAME = "JJB_TXT"
TEXT_W_FACTOR = 1.0     # 宽度因子 1（主人要的）

#: AutoCAD 原生剪贴板格式名。实测 AutoCAD 2025 用的就是这个名字；
#: Autodesk 2027 的剪贴板格式资料里也仍是 AutoCAD.r22。
ACAD_CLIP_FORMAT = "AutoCAD.r22"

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


# ---------------------------------------------------------------------------
# 与界面无关的 CAD 表模型
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CadTable:
    """一张 CAD 表：表头（数据列）+ 多行「电压(场所)」+ 数据。"""

    title: str
    headers: List[Tuple[str, ...]]
    rows: List[Tuple[str, List[str]]]
    scheme: str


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


# ---------------------------------------------------------------------------
# 排版：LINE + TEXT 图元
# ---------------------------------------------------------------------------
def _text_width(text: str, height: float) -> float:
    """粗略估字宽：中文/全角 1.0×字高，其余 0.58×字高。"""
    width = 0.0
    for ch in text:
        if ch == " ":
            width += 0.5 * height
        elif unicodedata.east_asian_width(ch) in ("W", "F"):
            width += 1.0 * height
        else:
            width += 0.58 * height
    return width


def _primitives(tables: Sequence[CadTable]):
    """把表排成 LINE / TEXT 图元（相对第一张标题左上角的坐标）。"""
    lines: List[Tuple[float, float, float, float]] = []
    texts: List[Tuple[float, float, float, str, int, str]] = []
    # texts 元素：(x, y, height, text, color, align) align: 'tc' 或 'l'

    y_top = 0.0
    for table in tables:
        data_widths: List[float] = []
        for idx, header in enumerate(table.headers):
            max_w = 0.0
            for li, line in enumerate(header):
                h = TEXT_H if li == 0 else SMALL_H
                max_w = max(max_w, _text_width(line, h))
            for _label, values in table.rows:
                max_w = max(max_w, _text_width(values[idx], TEXT_H))
            data_widths.append(max(MIN_DATA_W, max_w + PAD_X))

        label_widths = [_text_width(label, TEXT_H) for label, _values in table.rows]
        first_w = max(FIRST_COL_MIN,
                      (max(label_widths) + PAD_X) if label_widths else 0.0)

        # 标题比表格还长时，把差值均摊到数据列，保证标题不超过表宽
        title_w = _text_width(table.title, TITLE_H)
        total_w = first_w + sum(data_widths)
        need = title_w + 0.5 * TEXT_H
        if total_w < need and data_widths:
            extra = (need - total_w) / len(data_widths)
            data_widths = [w + extra for w in data_widths]
            total_w = first_w + sum(data_widths)

        title_baseline = y_top - TITLE_H
        texts.append((0.0, title_baseline, TITLE_H, table.title, 7, "l"))

        table_top = title_baseline - TITLE_GAP
        n_data = len(table.rows)
        table_bottom = table_top - HEADER_H - n_data * ROW_H

        xs = [0.0, first_w]
        for w in data_widths:
            xs.append(xs[-1] + w)

        # 横线：第一条是表头行底线，后面是数据行分隔线
        lines.append((0.0, table_top, total_w, table_top))
        header_bottom = table_top - HEADER_H
        lines.append((0.0, header_bottom, total_w, header_bottom))
        for k in range(1, n_data + 1):
            y = header_bottom - k * ROW_H
            lines.append((0.0, y, total_w, y))
        # 竖线
        for x in xs:
            lines.append((x, table_top, x, table_bottom))
        # 斜线表头：左上 → 右下（只跨表头行）
        lines.append((0.0, table_top, first_w, header_bottom))

        # 斜线表头两行字
        texts.append((0.68 * first_w, table_top - 0.30 * HEADER_H, DIAG_H,
                      "净距(mm)", 1, "tc"))
        texts.append((0.32 * first_w, table_top - 0.70 * HEADER_H, DIAG_H,
                      "电压(kV)", 1, "tc"))

        # 各数据列表头（表头行高度用 HEADER_H）
        for ci, header in enumerate(table.headers):
            cx = (xs[ci + 1] + xs[ci + 2]) / 2.0
            if len(header) == 1:
                texts.append((cx, table_top - 0.50 * HEADER_H, TEXT_H,
                              header[0], 1, "tc"))
            else:
                texts.append((cx, table_top - 0.30 * HEADER_H, TEXT_H,
                              header[0], 1, "tc"))
                texts.append((cx, table_top - 0.70 * HEADER_H, SMALL_H,
                              header[1], 1, "tc"))

        # 数据行（高度 ROW_H）
        for ri, (label, values) in enumerate(table.rows):
            cy = header_bottom - ROW_H * (ri + 0.5)
            texts.append((first_w / 2.0, cy, TEXT_H, label, 1, "tc"))
            for ci, value in enumerate(values):
                cx = (xs[ci + 1] + xs[ci + 2]) / 2.0
                texts.append((cx, cy, TEXT_H, value, 1, "tc"))

        y_top = table_bottom - TABLE_GAP

    return lines, texts


# ---------------------------------------------------------------------------
# DXF（R12 / AC1009）——AutoCAD 可直接当剪贴板来源读取
# ---------------------------------------------------------------------------
def _dxf_text(text: str) -> str:
    """GBK 能编的照写，编不了的用 AutoCAD 的 \\U+XXXX 转义。"""
    out = []
    for ch in str(text):
        try:
            ch.encode("gbk")
        except UnicodeEncodeError:
            out.append("\\U+%04X" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)


def _dxf_num(value: float) -> str:
    return f"{float(value):.4f}"


def build_cad_dxf(altitude_m: int, columns: Sequence) -> bytes:
    """生成最小 R12 DXF（GBK 编码），内容与截图表格一致。"""
    tables = build_cad_tables(altitude_m, columns)
    if not tables:
        raise ValueError("至少要有一个电压等级")

    lines, texts = _primitives(tables)
    out: List[str] = []

    def add(*values) -> None:
        out.extend(str(v) for v in values)

    # HEADER
    add(0, "SECTION", 2, "HEADER")
    add(9, "$ACADVER", 1, "AC1009")
    add(9, "$DWGCODEPAGE", 3, "ANSI_936")
    add(0, "ENDSEC")

    # TABLES：线型 / 图层 0 / 文字样式（国标工程字 gbenor + gbcbig、宽度因子 1）
    add(0, "SECTION", 2, "TABLES")
    add(0, "TABLE", 2, "LTYPE", 70, 1)
    add(0, "LTYPE", 2, "CONTINUOUS", 70, 64, 3, "Solid line",
        72, 65, 73, 0, 40, _dxf_num(0.0))
    add(0, "ENDTAB")
    add(0, "TABLE", 2, "LAYER", 70, 1)
    add(0, "LAYER", 2, "0", 70, 0, 62, 7, 6, "CONTINUOUS")
    add(0, "ENDTAB")
    add(0, "TABLE", 2, "STYLE", 70, 1)
    add(0, "STYLE", 2, STYLE_NAME, 70, 0, 40, "0.0", 41, "1.0", 50, "0.0",
        71, 0, 42, "2.5", 3, "gbenor.shx", 4, "gbcbig.shx")
    add(0, "ENDTAB")
    add(0, "ENDSEC")

    # ENTITIES：颜色 256 = ByLayer（0 层）
    add(0, "SECTION", 2, "ENTITIES")
    for x1, y1, x2, y2 in lines:
        add(0, "LINE", 8, "0", 62, 256,
            10, _dxf_num(x1), 20, _dxf_num(y1), 30, "0.0",
            11, _dxf_num(x2), 21, _dxf_num(y2), 31, "0.0")
    for x, y, h, text, _color, align in texts:
        add(0, "TEXT", 8, "0", 62, 256,
            10, _dxf_num(x), 20, _dxf_num(y), 30, "0.0",
            40, _dxf_num(h), 1, _dxf_text(text), 50, "0.0",
            41, "1.0", 7, STYLE_NAME)
        if align == "tc":
            add(72, 1, 11, _dxf_num(x), 21, _dxf_num(y), 31, "0.0", 73, 2)
    add(0, "ENDSEC", 0, "EOF")

    return ("\r\n".join(out) + "\r\n").encode("gbk")


# ---------------------------------------------------------------------------
# 临时文件 + AutoCAD 原生剪贴板
# ---------------------------------------------------------------------------
def _cad_temp_dir() -> Path:
    folder = Path(tempfile.gettempdir()) / "FatFishWorkbench"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_cad_dxf(altitude_m: int, columns: Sequence,
                  path: Optional[os.PathLike] = None) -> Path:
    """写 DXF 到临时目录（或指定路径），返回路径；临时文件留一天后自动清。"""
    data = build_cad_dxf(altitude_m, columns)
    if path is not None:
        target = Path(path)
        target.write_bytes(data)
        return target

    folder = _cad_temp_dir()
    # 顺手清掉一天前的旧导出；剪贴板只认最近这次，旧文件留着也占地方
    try:
        cutoff = time.time() - 86400
        for old in folder.glob("clearance_cad_*.dxf"):
            try:
                if old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass
    except OSError:
        pass

    fd, name = tempfile.mkstemp(prefix="clearance_cad_", suffix=".dxf",
                                dir=str(folder))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    except Exception:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise
    return Path(name)


def native_clipboard_blob(path: os.PathLike) -> bytes:
    """AutoCAD 原生剪贴板数据（1120 字节）：两个 MAX_PATH 路径 + "R15"。

    实测（AutoCAD 2025）：只放这一种格式、缓冲区里两条路径都指向 DXF 文件即可，
    图纸里 Ctrl+V 会直接调 PASTECLIP 插入 DXF 里的线/文字。
    """
    p = str(path)
    enc = p.encode("utf-16-le")
    if len(enc) > 518:
        raise ValueError("临时文件路径太长，AutoCAD 剪贴板放不下")
    buf = bytearray(1120)
    buf[0:len(enc)] = enc
    buf[520:520 + len(enc)] = enc
    buf[1040:1046] = "R15".encode("utf-16-le")
    return bytes(buf)


def _set_windows_clipboard(blob: bytes, fmt_name: str = ACAD_CLIP_FORMAT) -> None:
    """把二进制 blob 以指定注册格式放进 Windows 剪贴板（只放这一种格式）。"""
    if sys.platform != "win32":
        raise RuntimeError("导出到 CAD 目前只支持 Windows 版 AutoCAD")
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.RegisterClipboardFormatW.restype = wintypes.UINT
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    kernel32.GlobalAlloc.restype = wintypes.HANDLE
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
    kernel32.GlobalFree.restype = wintypes.HANDLE
    kernel32.GlobalFree.argtypes = [wintypes.HANDLE]

    fmt = user32.RegisterClipboardFormatW(fmt_name)
    if not fmt:
        raise OSError("注册剪贴板格式失败")

    if not user32.OpenClipboard(None):
        raise OSError("打开剪贴板失败（可能被别的程序占用）")
    try:
        if not user32.EmptyClipboard():
            raise OSError("清空剪贴板失败")
        h = kernel32.GlobalAlloc(0x0002, len(blob))  # GMEM_MOVEABLE
        if not h:
            raise OSError("分配剪贴板内存失败")
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            kernel32.GlobalFree(h)
            raise OSError("锁定剪贴板内存失败")
        try:
            ctypes.memmove(ptr, blob, len(blob))
        finally:
            kernel32.GlobalUnlock(h)
        if not user32.SetClipboardData(fmt, h):
            kernel32.GlobalFree(h)
            raise OSError("写入剪贴板失败")
    finally:
        user32.CloseClipboard()


def copy_cad_to_clipboard(altitude_m: int, columns: Sequence) -> Path:
    """生成 DXF + 放进 CAD 原生剪贴板；返回临时 DXF 路径（给界面提示用）。"""
    if sys.platform != "win32":
        raise RuntimeError("导出到 CAD 目前只支持 Windows 版 AutoCAD")
    path = write_cad_dxf(altitude_m, columns)
    _set_windows_clipboard(native_clipboard_blob(path))
    return path
