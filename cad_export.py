# -*- coding: utf-8 -*-
"""大肥鱼工作台 · 公用 CAD 导出模块。

给各计算模块（净距、入地电流、绝缘…）共用：把表格/线字生成 DXF，
再按 AutoCAD 原生剪贴板格式放进剪贴板，用户在 CAD **图纸区域直接 Ctrl+V**
（AutoCAD 提示「指定插入点」，点一下）就得到原生 LINE / TEXT，可编辑。

标准模板（2026-12-17 主人定：以后出什么图都用这一套）
------------------------------------------------------
- 模板 / 标准库：``cad_standard/标注模板.dwg``；复核样本：``cad_standard/标注模板_复核.dwg``
- 规格 + 坑：见 ``docs/cad-template-standard.md``（改样式/出图前先读）
- 多行引线行间距 400 是 MLEADER 对象的设置（行距比例 0.685714…），DXF→DWG 会被打回 1.0，
  必须用 AutoCAD COM 设 TextLineSpacingDistance=400（详见那份文档）

其它模块怎么用
--------------
1. 组装 ``CadTable``（表头每列一个 tuple，多行表头就放多行文字；行 = 标签 + 各列值）::

       from cad_export import CadTable, copy_tables_to_clipboard

       tables = [CadTable(
           title="某某表",
           headers=[("A1",), ("A2",)],
           rows=[("35kV(户外)", ["470", "470"])],
       )]
       copy_tables_to_clipboard(tables)

2. 若已有自己的 LINE/TEXT 图元，可直接调用
   ``build_dxf_from_primitives(lines, texts)`` / ``copy_dxf_bytes_to_clipboard(data)``；
   线是 ``(x1, y1, x2, y2)``，文字是 ``(x, y, height, text, color, align)``，
   align 为 ``"tc"``（居中）或 ``"l"``（左对齐），color 参数当前统一写 ByLayer。

统一样式（所有模块共用，不要各写一套）
------------------------------------
- 文字样式名 ``JJB_TXT``；
- 字体：国标工程字 ``gbenor.shx`` + 大字体 ``gbcbig.shx``；
- 宽度因子 ``1``；
- 数据字高 350、标题 400、最小字高 300；
- 颜色全部 ByLayer（DXF 颜色号 256），放在 0 层；
- 表头行高 800、数据行高 600，首列下限 8×字高。

生成的临时 DXF 放在 ``%TEMP%/FatFishWorkbench/``，剪贴板只存路径，所以文件要留着；
本模块写新文件时顺手清掉一天前的旧导出。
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

# ---------------------------------------------------------------------------
# 统一样式 / 版面尺寸（各模块共用的唯一出处）
# ---------------------------------------------------------------------------
TEXT_H = 350.0          # 数据/单元格文字高度
TITLE_H = 400.0         # 标题文字高度
SMALL_H = 300.0         # 最小文字高度（如 0.4kV 表头第二行），不低于 300
DIAG_H = 300.0          # 斜线表头里两行字
HEADER_H = 800.0        # 第一行（表头行）高度
ROW_H = 600.0           # 其余数据行高度
TITLE_GAP = 350.0       # 标题基线到表顶线的距离
TABLE_GAP = 650.0       # 上一张表底线到下一张标题顶的距离
PAD_X = 0.95 * TEXT_H   # 单元格左右留白（总留白）
FIRST_COL_MIN = 8.0 * TEXT_H
MIN_DATA_W = 2.6 * TEXT_H

STYLE_NAME = "JJB_TXT"
STYLE_FONT = "gbenor.shx"        # 国标工程字（西文/数字）
STYLE_BIGFONT = "gbcbig.shx"     # 大字体（中文工程字）
TEXT_W_FACTOR = 1.0              # 宽度因子 1
COLOR_BYLAYER = 256              # DXF 颜色号 256 = ByLayer

#: AutoCAD 原生剪贴板格式名。实测 AutoCAD 2025 用的就是这个名字；
#: Autodesk 2027 的剪贴板格式资料里也仍是 AutoCAD.r22。
ACAD_CLIP_FORMAT = "AutoCAD.r22"


# ---------------------------------------------------------------------------
# 从主人 base.dwg 搬来的样式（2026-12-17）——画接地网图时用
#   · 标注样式   seikentsukaiNB   （SEIKENTSUKAI_DIMSTYLE）
#   · 多行引线   seikentsukaiNB   （SEIKENTSUKAI_MLEADERSTYLE）
#   · 线型       接地线           （GROUND_LINETYPE，复杂线型：文字 "/" + 短线）
# 所有文字样式统一换成我们库里的标准字 JJB_TXT（STYLE_NAME）：
#   原 dimtxsty=“工程字”、line 文字样式=EESLTYPE → 全改 JJB_TXT；
#   多行引线原来指的就是 JJB_TXT。
# ---------------------------------------------------------------------------
SEIKENTSUKAI_NAME = "seikentsukaiNB"

#: 标注样式 seikentsukaiNB 的全部非默认值（dimtxsty 已换成 JJB_TXT）
SEIKENTSUKAI_DIMSTYLE = {
    "dimscale": 100.0, "dimasz": 1.5, "dimexo": 0.0, "dimdli": 0.0,
    "dimexe": 1.0, "dimfxl": 2.0, "dimtih": 0, "dimtoh": 0, "dimtad": 1,
    "dimtxt": 3.0, "dimcen": 0.0, "dimgap": 0.3, "dimtofl": 1, "dimtix": 1,
    "dimclrd": 3, "dimclre": 3, "dimclrt": 3, "dimdec": 0, "dimtdec": 0,
    "dimtmove": 1, "dimatfit": 0, "dimfxlon": 1, "dimlwd": 18, "dimlwe": 15,
    "dimblk": "", "dimblk1": "", "dimblk2": "", "dimldrblk": "",
    "dimtxsty": STYLE_NAME,
}

#: 多行引线样式 seikentsukaiNB（文字样式 JJB_TXT；箭头块 _None、大小 0 = 不画箭头）
SEIKENTSUKAI_MLEADERSTYLE = {
    "content_type": 2, "draw_mleader_order_type": 1, "draw_leader_order_type": 0,
    "max_leader_segments_points": 2,
    "first_segment_angle_constraint": 0.0, "second_segment_angle_constraint": 0.0,
    "leader_type": 1, "leader_line_color": -1056964608,
    "leader_linetype": "ByBlock", "leader_lineweight": -2,
    "has_landing": 1, "landing_gap_size": 2.0, "has_dogleg": 1, "dogleg_length": 0.0,
    "arrow_head": "_None", "arrow_head_size": 0.0, "default_text_content": "9",
    "text_style": STYLE_NAME,
    "text_left_attachment_type": 6, "text_right_attachment_type": 6,
    # 2026-12-17 主人按粘进来的多行引线调：文字居中（2）、文字颜色 ByBlock
    "text_angle_type": 1, "text_alignment_type": 2,
    "text_color": -1073741824, "char_height": 350.0, "has_text_frame": 0,
    "text_align_always_left": 0, "align_space": 4.0,
    "block_color": -1056964608, "block_scale_x": 1.0, "block_scale_y": 1.0,
    "block_scale_z": 1.0, "has_block_scaling": 1, "block_rotation": 0.0,
    "has_block_rotation": 1, "block_connection_type": 0, "scale": 1.0,
    "overwrite_property_value": 0, "is_annotative": 0, "break_gap_size": 0.125,
    "text_attachment_direction": 0, "text_bottom_attachment_type": 9,
    "text_top_attachment_type": 9,
}

#: 复杂线型“接地线”：文字 "/"（样式 JJB_TXT）+ 500 线 + 200 空 + 60 线 + 200 空；总长 1460
GROUND_LINETYPE = {
    "name": "接地线",
    "description": " 接地线",
    "length": 1460.0,
    "elements": [
        {"length": 500.0, "text": "/", "text_style": STYLE_NAME,
         "scale": 200.0, "rotation": 0.0, "x_offset": 0.0, "y_offset": -100.0},
        {"length": 500.0},
        {"length": -200.0},
        {"length": 60.0},
        {"length": -200.0},
    ],
}


# ---------------------------------------------------------------------------
# 通用表模型
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CadTable:
    """一张 CAD 表：标题 + 表头（数据列）+ 多行数据。

    第一列宽格子左上/右下两个斜线表头文字默认是「净距(mm)」「电压(kV)」，
    其它模块可按需覆盖 ``corner_top`` / ``corner_bottom``。
    """

    title: str
    headers: List[Tuple[str, ...]]
    rows: List[Tuple[str, List[str]]]
    scheme: str = ""
    corner_top: str = "净距(mm)"
    corner_bottom: str = "电压(kV)"


# ---------------------------------------------------------------------------
# 排版：LINE + TEXT 图元
# ---------------------------------------------------------------------------
def text_width(text: str, height: float) -> float:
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


def layout_tables(tables: Sequence[CadTable]):
    """把若干张表排成 LINE / TEXT 图元（相对第一张标题左上角的坐标）。

    返回 ``(lines, texts)``：
    - lines: ``[(x1, y1, x2, y2), ...]``
    - texts: ``[(x, y, height, text, color, align), ...]``，align 为 ``"tc"`` / ``"l"``
    """
    lines: List[Tuple[float, float, float, float]] = []
    texts: List[Tuple[float, float, float, str, int, str]] = []

    y_top = 0.0
    for table in tables:
        data_widths: List[float] = []
        for idx, header in enumerate(table.headers):
            max_w = 0.0
            for li, line in enumerate(header):
                h = TEXT_H if li == 0 else SMALL_H
                max_w = max(max_w, text_width(line, h))
            for _label, values in table.rows:
                max_w = max(max_w, text_width(values[idx], TEXT_H))
            data_widths.append(max(MIN_DATA_W, max_w + PAD_X))

        label_widths = [text_width(label, TEXT_H) for label, _values in table.rows]
        first_w = max(FIRST_COL_MIN,
                      (max(label_widths) + PAD_X) if label_widths else 0.0)

        # 标题比表格还长时，把差值均摊到数据列，保证标题不超过表宽
        title_w = text_width(table.title, TITLE_H)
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
        header_bottom = table_top - HEADER_H
        table_bottom = header_bottom - n_data * ROW_H

        xs = [0.0, first_w]
        for w in data_widths:
            xs.append(xs[-1] + w)

        # 横线：第一条是表头上线，随后是表头底线，再是各数据行底线
        lines.append((0.0, table_top, total_w, table_top))
        lines.append((0.0, header_bottom, total_w, header_bottom))
        for k in range(1, n_data + 1):
            y = header_bottom - k * ROW_H
            lines.append((0.0, y, total_w, y))
        # 竖线
        for x in xs:
            lines.append((x, table_top, x, table_bottom))
        # 斜线表头：左上 → 右下（只跨表头行）
        lines.append((0.0, table_top, first_w, header_bottom))

        # 斜线表头两行字（默认「净距(mm)/电压(kV)」，其它模块可自定义）
        texts.append((0.68 * first_w, table_top - 0.30 * HEADER_H, DIAG_H,
                      table.corner_top, 1, "tc"))
        texts.append((0.32 * first_w, table_top - 0.70 * HEADER_H, DIAG_H,
                      table.corner_bottom, 1, "tc"))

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


# 兼容旧调用名（只有内部旧脚本用过）
_primitives = layout_tables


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


def build_dxf_from_primitives(lines: Sequence[Tuple[float, float, float, float]],
                              texts: Sequence[Tuple[float, float, float, str, int, str]]
                              ) -> bytes:
    """由 LINE/TEXT 图元生成最小 R12 DXF（GBK 编码，带统一工程字样式）。"""
    out: List[str] = []

    def add(*values) -> None:
        out.extend(str(v) for v in values)

    # HEADER
    add(0, "SECTION", 2, "HEADER")
    add(9, "$ACADVER", 1, "AC1009")
    add(9, "$DWGCODEPAGE", 3, "ANSI_936")
    add(0, "ENDSEC")

    # TABLES：线型 / 图层 0 / 文字样式（工程字 gbenor + gbcbig、宽度因子 1）
    add(0, "SECTION", 2, "TABLES")
    add(0, "TABLE", 2, "LTYPE", 70, 1)
    add(0, "LTYPE", 2, "CONTINUOUS", 70, 64, 3, "Solid line",
        72, 65, 73, 0, 40, _dxf_num(0.0))
    add(0, "ENDTAB")
    add(0, "TABLE", 2, "LAYER", 70, 1)
    add(0, "LAYER", 2, "0", 70, 0, 62, 7, 6, "CONTINUOUS")
    add(0, "ENDTAB")
    add(0, "TABLE", 2, "STYLE", 70, 1)
    add(0, "STYLE", 2, STYLE_NAME, 70, 0, 40, "0.0",
        41, _dxf_num(TEXT_W_FACTOR), 50, "0.0", 71, 0, 42, "2.5",
        3, STYLE_FONT, 4, STYLE_BIGFONT)
    add(0, "ENDTAB")
    add(0, "ENDSEC")

    # ENTITIES：颜色 256 = ByLayer（0 层）
    add(0, "SECTION", 2, "ENTITIES")
    for x1, y1, x2, y2 in lines:
        add(0, "LINE", 8, "0", 62, COLOR_BYLAYER,
            10, _dxf_num(x1), 20, _dxf_num(y1), 30, "0.0",
            11, _dxf_num(x2), 21, _dxf_num(y2), 31, "0.0")
    for x, y, h, text, _color, align in texts:
        add(0, "TEXT", 8, "0", 62, COLOR_BYLAYER,
            10, _dxf_num(x), 20, _dxf_num(y), 30, "0.0",
            40, _dxf_num(h), 1, _dxf_text(text), 50, "0.0",
            41, _dxf_num(TEXT_W_FACTOR), 7, STYLE_NAME)
        if align == "tc":
            add(72, 1, 11, _dxf_num(x), 21, _dxf_num(y), 31, "0.0", 73, 2)
    add(0, "ENDSEC", 0, "EOF")

    return ("\r\n".join(out) + "\r\n").encode("gbk")


def build_dxf(tables: Sequence[CadTable]) -> bytes:
    """把若干张 ``CadTable`` 排成 DXF 字节。"""
    if not tables:
        raise ValueError("至少要有一张表")
    lines, texts = layout_tables(tables)
    return build_dxf_from_primitives(lines, texts)


# ---------------------------------------------------------------------------
# 临时文件 + AutoCAD 原生剪贴板
# ---------------------------------------------------------------------------
def _cad_temp_dir() -> Path:
    folder = Path(tempfile.gettempdir()) / "FatFishWorkbench"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_dxf_bytes(data: bytes, path: Optional[os.PathLike] = None,
                    prefix: str = "cad_export_") -> Path:
    """把 DXF 字节写到临时目录（或指定路径），返回路径；临时文件留一天后自动清。"""
    if path is not None:
        target = Path(path)
        target.write_bytes(data)
        return target

    folder = _cad_temp_dir()
    # 顺手清掉一天前的旧导出；剪贴板只认最近这次，旧文件留着也占地方
    try:
        cutoff = time.time() - 86400
        for old in folder.glob("*.dxf"):
            try:
                if old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass
    except OSError:
        pass

    fd, name = tempfile.mkstemp(prefix=prefix, suffix=".dxf",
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


def write_dxf(tables: Sequence[CadTable], path: Optional[os.PathLike] = None,
              prefix: str = "cad_export_") -> Path:
    """把若干张表写成 DXF 文件，返回路径。"""
    return write_dxf_bytes(build_dxf(tables), path=path, prefix=prefix)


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


def copy_dxf_bytes_to_clipboard(data: bytes, prefix: str = "cad_export_") -> Path:
    """写 DXF + 放进 CAD 原生剪贴板；返回临时 DXF 路径。"""
    if sys.platform != "win32":
        raise RuntimeError("导出到 CAD 目前只支持 Windows 版 AutoCAD")
    path = write_dxf_bytes(data, prefix=prefix)
    _set_windows_clipboard(native_clipboard_blob(path))
    return path


def copy_tables_to_clipboard(tables: Sequence[CadTable],
                             prefix: str = "cad_export_") -> Path:
    """通用入口：把若干张 CadTable 写 DXF 并放进 CAD 原生剪贴板。"""
    return copy_dxf_bytes_to_clipboard(build_dxf(tables), prefix=prefix)


__all__ = [
    "CadTable",
    "STYLE_NAME", "STYLE_FONT", "STYLE_BIGFONT", "TEXT_W_FACTOR",
    "COLOR_BYLAYER", "ACAD_CLIP_FORMAT",
    "SEIKENTSUKAI_NAME", "SEIKENTSUKAI_DIMSTYLE", "SEIKENTSUKAI_MLEADERSTYLE",
    "GROUND_LINETYPE",
    "TEXT_H", "TITLE_H", "SMALL_H", "DIAG_H", "HEADER_H", "ROW_H",
    "text_width", "layout_tables",
    "build_dxf_from_primitives", "build_dxf",
    "write_dxf_bytes", "write_dxf",
    "native_clipboard_blob",
    "copy_dxf_bytes_to_clipboard", "copy_tables_to_clipboard",
]
