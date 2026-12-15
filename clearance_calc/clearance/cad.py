# -*- coding: utf-8 -*-
"""净距结果 → AutoCAD：生成 AutoLISP 代码，复制到剪贴板后在 CAD 命令行粘贴。

样式照设计人给的截图：

    35KV配电装置的最小安全净距按海拔3000m修正如下：
    ┌──────────────┬────┬────┬────┬────┬────┬────┐
    │＼ 净距(mm)   │ A1 │ A2 │ B1 │ B2 │ C  │ D  │
    │  ＼          │    │    │    │    │    │    │
    │电压(kV) ＼   │    │    │    │    │    │    │
    │              ├────┼────┼────┼────┼────┼────┤
    │ 35KV(户外)   │470 │470 │1220│570 │2970│2470│
    └──────────────┴────┴────┴────┴────┴────┴────┘

- 多个电压等级 / 户内户外合并成一张多行大表（一行一个「电压(场所)」）；
- 0.4kV 用 GB 50053 原行项目，另起一张同样样式的表；
- 标题白色（ACI 7），表格线和字红色（ACI 1）；
- 生成的是原生 LINE + 单行 TEXT（放在一个块里，可炸开、可改层改色），
  不是 OLE 图片；
- 拉丁字体用宋体（simsun.ttc），文字样式名 ``JJB_TXT``。
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import List, Sequence, Tuple

from . import tables as T
from .table import build_tables

# ---------------------------------------------------------------------------
# 版面尺寸（绘图单位；插入时还可以在 CAD 里给缩放比例）
# ---------------------------------------------------------------------------
TEXT_H = 300.0          # 单元格文字高度
TITLE_H = 360.0         # 标题文字高度
SMALL_H = 210.0         # 0.4kV 表头第二行（适用范围）文字高度
DIAG_H = 255.0          # 斜线表头里两行字的文字高度
ROW_H = 650.0           # 每行高度
TITLE_GAP = 300.0       # 标题基线到表顶线的距离
TABLE_GAP = 600.0       # 上一张表底线到下一张标题顶的距离
PAD_X = 0.95 * TEXT_H   # 单元格左右留白（总留白）
FIRST_COL_MIN = 6.5 * TEXT_H
MIN_DATA_W = 2.6 * TEXT_H

STYLE_NAME = "JJB_TXT"

# 0.4kV 表头第二行（短适用范围，避免原表长句把列撑得过宽）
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
    return f"{result.voltage_kv:g}KV({where})"


def _title(results, altitude_m: int) -> str:
    kvs = {round(float(r.voltage_kv), 3) for r in results}
    if len(kvs) == 1:
        prefix = f"{next(iter(kvs)):g}KV"
    else:
        prefix = ""
    return f"{prefix}配电装置的最小安全净距按海拔{int(altitude_m)}m修正如下："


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
# LISP 生成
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


def _lisp_string(text: str) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _num(value: float) -> str:
    return f"{value:.1f}"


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
        n_grid_rows = 1 + n_data                  # 表头 + 数据行
        table_bottom = table_top - n_grid_rows * ROW_H

        xs = [0.0, first_w]
        for w in data_widths:
            xs.append(xs[-1] + w)

        # 横线
        for k in range(n_grid_rows + 1):
            y = table_top - k * ROW_H
            lines.append((0.0, y, total_w, y))
        # 竖线
        for x in xs:
            lines.append((x, table_top, x, table_bottom))
        # 斜线表头：左上 → 右下
        lines.append((0.0, table_top, first_w, table_top - ROW_H))

        # 斜线表头两行字
        texts.append((0.68 * first_w, table_top - 0.30 * ROW_H, DIAG_H,
                      "净距(mm)", 1, "tc"))
        texts.append((0.32 * first_w, table_top - 0.70 * ROW_H, DIAG_H,
                      "电压(kV)", 1, "tc"))

        # 各数据列表头
        for ci, header in enumerate(table.headers):
            cx = (xs[ci + 1] + xs[ci + 2]) / 2.0
            if len(header) == 1:
                texts.append((cx, table_top - 0.50 * ROW_H, TEXT_H,
                              header[0], 1, "tc"))
            else:
                texts.append((cx, table_top - 0.30 * ROW_H, TEXT_H,
                              header[0], 1, "tc"))
                texts.append((cx, table_top - 0.70 * ROW_H, SMALL_H,
                              header[1], 1, "tc"))

        # 数据行
        for ri, (label, values) in enumerate(table.rows):
            cy = table_top - ROW_H * (1 + ri + 0.5)
            texts.append((first_w / 2.0, cy, TEXT_H, label, 1, "tc"))
            for ci, value in enumerate(values):
                cx = (xs[ci + 1] + xs[ci + 2]) / 2.0
                texts.append((cx, cy, TEXT_H, value, 1, "tc"))

        y_top = table_bottom - TABLE_GAP

    return lines, texts


_DEF_LINE = (
    "(defun _jjl (a b c d) (entmake (list '(0 . \"LINE\") "
    "'(100 . \"AcDbEntity\") '(8 . \"0\") '(62 . 1) '(100 . \"AcDbLine\") "
    "(cons 10 (list a b 0.0)) (cons 11 (list c d 0.0)))))"
)
_DEF_CENTER = (
    "(defun _jjc (x y h s) (entmake (list '(0 . \"TEXT\") "
    "'(100 . \"AcDbEntity\") '(8 . \"0\") '(62 . 1) '(100 . \"AcDbText\") "
    "(cons 10 (list x y 0.0)) (cons 40 h) (cons 1 s) "
    "'(7 . \"JJB_TXT\") '(41 . 0.7) '(72 . 1) "
    "(cons 11 (list x y 0.0)) '(73 . 2))))"
)
_DEF_TITLE = (
    "(defun _jjh (x y h s) (entmake (list '(0 . \"TEXT\") "
    "'(100 . \"AcDbEntity\") '(8 . \"0\") '(62 . 7) '(100 . \"AcDbText\") "
    "(cons 10 (list x y 0.0)) (cons 40 h) (cons 1 s) "
    "'(7 . \"JJB_TXT\") '(41 . 0.7))))"
)

#: CAD 命令行/脚本单行输入约 2048 字符，超过会被截断（2026-12-15 实测）。
#: 所以剪贴板里的 LISP 拆成多行独立表达式，每行控制在下面这个长度以内；
#: 最后一行才停下来问插入点，前面各行不打断命令行执行。
MAX_LINE = 1600


def _pack_calls(calls: Sequence[str], limit: int = MAX_LINE) -> List[str]:
    """把若干顶层调用打包成 `(progn ...)` 行，每行不超过 limit 字符。"""
    out: List[str] = []
    cur: List[str] = []
    cur_len = len("(progn )")

    def flush():
        if cur:
            out.append("(progn " + " ".join(cur) + ")")
            cur.clear()

    for call in calls:
        add_len = len(call) + (1 if cur else 0)
        if cur and cur_len + add_len > limit:
            flush()
            cur_len = len("(progn )")
            add_len = len(call)
        cur.append(call)
        cur_len += add_len
    flush()
    return out


def build_cad_lisp(altitude_m: int, columns: Sequence) -> str:
    """生成多行 AutoLISP：在 CAD 命令行粘贴后，提示插入点和缩放比例。

    每行都是完整表达式（CAD 命令行单行约 2048 字符，不能写成一整行）。
    前面各行先建文字样式、建块、放图元，最后一行才 ``getpoint`` 问插入点，
    这样整段粘贴到命令行时不会被中间提示打乱。
    """
    tables = build_cad_tables(altitude_m, columns)
    if not tables:
        raise ValueError("至少要有一个电压等级")

    lines, texts = _primitives(tables)
    out: List[str] = [
        _DEF_LINE,
        _DEF_CENTER,
        _DEF_TITLE,
        # 文字样式（没有才建）：宋体，宽度因子 0.7（和截图/工程图常见的窄体一致）
        f"(if (not (tblsearch \"STYLE\" \"{STYLE_NAME}\")) "
        "(entmake (list '(0 . \"STYLE\") '(100 . \"AcDbSymbolTableRecord\") "
        "'(100 . \"AcDbTextStyleTableRecord\") "
        f"'(2 . \"{STYLE_NAME}\") '(70 . 0) '(40 . 0.0) '(41 . 0.7) "
        "'(50 . 0.0) '(71 . 0) '(42 . 2.5) '(3 . \"simsun.ttc\") '(4 . \"\"))))",
        # 块名：JJB_<时间>，点换成下划线；然后开始块定义
        "(progn (setq _jjb (strcat \"JJB_\" "
        "(vl-string-translate \".\" \"_\" (rtos (getvar \"CDATE\") 2 6)))) "
        "(entmake (list '(0 . \"BLOCK\") '(100 . \"AcDbEntity\") '(8 . \"0\") "
        "'(100 . \"AcDbBlockBegin\") (cons 2 _jjb) '(70 . 0) "
        "'(10 0.0 0.0 0.0) (cons 3 _jjb) '(1 . \"\"))))",
    ]

    calls: List[str] = []
    for x1, y1, x2, y2 in lines:
        calls.append(f"(_jjl {_num(x1)} {_num(y1)} {_num(x2)} {_num(y2)})")
    for x, y, h, text, _color, align in texts:
        fn = "_jjc" if align == "tc" else "_jjh"
        calls.append(
            f"({fn} {_num(x)} {_num(y)} {_num(h)} {_lisp_string(text)})"
        )
    out.extend(_pack_calls(calls))

    out.append(
        "(entmake '((0 . \"ENDBLK\") (100 . \"AcDbEntity\") (8 . \"0\") "
        "(100 . \"AcDbBlockEnd\")))"
    )
    out.append(
        "(progn "
        "(setq _jjp (getpoint \"\\n指定净距表插入点: \")) "
        "(if _jjp (progn "
        "(setq _jjs (getreal \"\\n缩放比例 <1>: \")) "
        "(if (not _jjs) (setq _jjs 1.0)) "
        "(entmake (list '(0 . \"INSERT\") '(100 . \"AcDbEntity\") "
        "'(8 . \"0\") '(100 . \"AcDbBlockReference\") (cons 2 _jjb) "
        "(cons 10 _jjp) (cons 41 _jjs) (cons 42 _jjs) (cons 43 _jjs))) "
        "(princ (strcat \"\\n净距表已插入（块 \" _jjb \"）\")))) "
        "(princ))"
    )
    return "\n".join(out)
