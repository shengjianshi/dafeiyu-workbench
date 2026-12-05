# -*- coding: utf-8 -*-
"""把多个电压等级的结果拼成一张"修正后安全净距"表。

格式对齐设计说明里的 表 3.3-7 / 表 7.3：

    ┌──────┬──────────────────┬─────────────────┬─────────────────┐
    │ 符号 │ 适用范围         │      110kV      │      35kV       │
    │      │                  ├────────┬────────┼────────┬────────┤
    │      │                  │  户内  │  户外  │  户内  │  户外  │
    ├──────┼──────────────────┼────────┼────────┼────────┼────────┤
    │ A1   │ 带电部分至接地…  │  1070  │  1130  │   345  │   460  │
    ...
    │ E    │ 通过屋外的出线…  │  5000  │        │  4000  │        │

用法：
    from clearance import build_tables
    tabs = build_tables(2800, ["110J户内", "110J", "35户内", "35", "10户内", "10"])
    print(tabs[0])
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple, Union

from . import core, tables as T

__all__ = ["Column", "Table", "build_tables", "parse_column"]

# 粘到 Word 用：小四(12pt)、首行不缩进（否则 Word 会套用它自己的"首行缩进 2 字符"）
# 注意：Word 的 HTML 导入很挑——<td>/<table> 上只要有 style 属性，<style> 里的段落类
# （用来把"首行缩进"压成 0）就会失效，于是每个格子都带上文档正文的"首行缩进 2 字符"。
# 所以：边框/内边距走 table 的 border/cellpadding 属性，缩进走类，字号/对齐走内联。
_HEAD_STYLE = (
    '<style type="text/css">'
    'p.tc{text-indent:0pt;margin:0pt;}'
    'p.tt{text-indent:0pt;margin:0pt 0pt 6pt 0pt;}'
    '</style>')
_TC = 'class="tc" style="font-size:12pt;text-align:center;"'
_TC_LEFT = 'class="tc" style="font-size:12pt;text-align:left;"'
_TT = 'class="tt" style="font-size:12pt;"'
_TT_BOLD = 'class="tt" style="font-size:12pt;font-weight:bold;"'
_TABLE_TAG = '<table border="1" cellspacing="0" cellpadding="3">' 


ColumnSpec = Union[str, Tuple, "Column"]




def _xml_escape(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _rtf_text(text: str) -> str:
    r"""RTF 里中文写成 \uNNNN?，反斜杠等要转义。"""
    out = []
    for ch in str(text):
        code = ord(ch)
        if ch in "\\{}":
            out.append("\\" + ch)
        elif code < 128:
            out.append(ch)
        else:
            out.append(f"\\u{code}?")
    return "".join(out)

def _kv(col: "Column") -> float:
    """取列的标称电压（kV）。"""
    return core._parse_voltage(col.voltage, col.grounding)[0]


# ---------------------------------------------------------------------------
# 列定义
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Column:
    """一列 = 一个电压等级 + 场所。"""

    voltage: Union[float, str]
    indoor: bool = False
    grounding: Optional[str] = None
    custom_label: Optional[str] = None

    @property
    def label(self) -> str:
        if self.custom_label:
            return self.custom_label
        v, g, _ = core._parse_voltage(self.voltage, self.grounding)
        j = "(J)" if g == "J" and v < 750 else ""
        return f"{v:g}kV{j}（{'户内' if self.indoor else '户外'}）"

    @property
    def short_label(self) -> str:
        """两级表头里第二行用的"户内/户外"（custom_label 只换分组名）。"""
        return "户内" if self.indoor else "户外"

    @property
    def scheme(self) -> str:
        return "gb" if _kv(self) <= 1 else "dlt"


def _grounding_of(text: str) -> Optional[str]:
    """110kV 有 J / 非 J 两列：不带 J 的按非直接接地，其余交给 core 的默认。"""
    text = str(text).strip().upper()
    if text.endswith("J"):
        return "J"
    if text in ("110", "110.0"):
        return "N"
    return None


def parse_column(spec: ColumnSpec) -> Column:
    """接受几种写法：35 / "35" / "35J" / "35户内" / "35(户内)" / (35, True) / Column(...)。"""
    if isinstance(spec, Column):
        return spec
    if isinstance(spec, tuple):
        if not spec:
            raise ValueError("列定义不能为空")
        return Column(spec[0], bool(spec[1]) if len(spec) > 1 else False,
                      _grounding_of(spec[0]))
    if isinstance(spec, (int, float)):
        return Column(spec)

    text = str(spec).strip()
    if not text:
        raise ValueError("列定义不能为空")
    text = text.replace("（", "(").replace("）", ")")

    indoor = "内" in text          # 户内 / 屋内 / (内)
    text = re.sub(r"[（(][^)）]*[)）]", "", text).strip()
    for kw in ("户内", "屋内", "户外", "屋外", "内", "外"):
        if text.endswith(kw):
            text = text[: -len(kw)].strip()
            break
    return Column(text, indoor, _grounding_of(text))


# ---------------------------------------------------------------------------
# 表格
# ---------------------------------------------------------------------------
@dataclass
class Table:
    """一张"修正后安全净距"表：两级表头（电压 + 户内/户外）。"""

    title: str
    groups: List[Tuple[str, List[str]]]     # [("110kV", ["户内", "户外"]), ...]
    rows: List[Tuple[str, str, List[Optional[float]]]]
    scheme: str
    altitude_m: int
    columns: List[Column] = field(default_factory=list)
    results: List[core.Result] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    # -- 表头 ---------------------------------------------------------------
    @property
    def headers(self) -> Tuple[str, ...]:
        """扁平列名（写 Markdown / CSV 用）：110kV 户内、110kV 户外 …"""
        flat = [f"{g} {c}" for g, kids in self.groups for c in kids]
        return ("符号", "适用范围") + tuple(flat)

    @property
    def header_rows(self) -> List[List[str]]:
        """两级表头（给 QTableWidget 铺两行用）。"""
        top = ["符号", "适用范围"]
        bottom = ["", ""]
        for g, kids in self.groups:
            top.append(g)
            bottom.append(kids[0])
            for kid in kids[1:]:
                top.append("")
                bottom.append(kid)
        return [top, bottom]

    @property
    def spans(self) -> List[Tuple[int, int, int, int]]:
        """QTableWidget.setSpan 用的合并信息：(row, col, rowSpan, colSpan)。"""
        spans = [(0, 0, 2, 1), (0, 1, 2, 1)]
        col = 2
        for _g, kids in self.groups:
            if len(kids) > 1:
                spans.append((0, col, 1, len(kids)))
            col += len(kids)
        return spans

    @property
    def header_row_count(self) -> int:
        return 2

    # -- 内容 ---------------------------------------------------------------
    def _cell(self, symbol: str, value: Optional[float]) -> str:
        # 没有值的格子统一填 "/"（设计表格里的"无此项"写法）
        if value is None:
            return "/"
        return f"{value:.0f}"

    def body_matrix(self) -> List[List[str]]:
        """不含表头的二维字符串矩阵。"""
        return [[sym, scope] + [self._cell(sym, v) for v in values]
                for sym, scope, values in self.rows]

    def to_matrix(self) -> List[List[str]]:
        """表头（2 行）+ 主体的完整矩阵，可直接铺进 QTableWidget。"""
        return [list(r) for r in self.header_rows] + self.body_matrix()

    def to_rtf(self, notes: Optional[Sequence[str]] = None) -> str:
        """RTF 表格：Word/WPS 粘出来就是真表格，小四、首行不缩进（不受文档样式影响）。"""
        n = len(self.header_rows[0])
        width = 9000 // n
        bounds = [(i + 1) * width for i in range(n)]

        def span_at(row: int, col: int):
            for sp in self.spans:
                if sp[0] == row and sp[1] == col:
                    return sp
            return None

        def v_covered(row: int, col: int) -> bool:
            return any(sp[0] < row and sp[1] <= col < sp[1] + sp[3]
                       and row < sp[0] + sp[2] for sp in self.spans)

        rows: List[List[dict]] = []
        for row_index in (0, 1):
            cells, col = [], 0
            while col < n:
                sp = span_at(row_index, col)
                if sp:
                    _r, _c, row_span, col_span = sp
                    cells.append(dict(text=self.header_rows[row_index][col],
                                      cs=col_span, rs=row_span, align=r"\qc",
                                      v_first=row_span > 1, v_cont=False))
                    col += col_span
                    continue
                cells.append(dict(text="" if v_covered(row_index, col)
                                  else self.header_rows[row_index][col],
                                  cs=1, rs=1, align=r"\qc",
                                  v_first=False, v_cont=v_covered(row_index, col)))
                col += 1
            rows.append(cells)

        for body in self.body_matrix():
            rows.append([dict(text=body[i], cs=1, rs=1,
                              align=r"\ql" if i == 1 else r"\qc",
                              v_first=False, v_cont=False) for i in range(n)])

        def emit_row(cells: List[dict]) -> str:
            out = [r"\trowd\trgaph108\trleft0\trpaddl60\trpaddr60"]
            col = 0
            for cell in cells:
                cs = cell["cs"]
                for k in range(cs):
                    flags = []
                    if cs > 1:
                        flags.append(r"\clmgf" if k == 0 else r"\clmrg")
                    if cell["v_first"]:
                        flags.append(r"\clvmgf")
                    if cell["v_cont"]:
                        flags.append(r"\clvmrg")
                    top = r"\clbrdrt\brdrs\brdrw10"
                    left = r"\clbrdrl\brdrs\brdrw10"
                    bottom = r"\clbrdrb\brdrs\brdrw10"
                    right = r"\clbrdrr\brdrs\brdrw10"
                    if cs > 1 and k > 0:
                        left = r"\clbrdrl\brdrnil"
                    if cs > 1 and k < cs - 1:
                        right = r"\clbrdrr\brdrnil"
                    if cell["v_cont"]:
                        top = r"\clbrdrt\brdrnil"
                    out.append(top + left + bottom + right
                               + "".join(flags) + f"\\cellx{bounds[col + k]}")
                col += cs
            for cell in cells:
                content = "" if cell["v_cont"] else _rtf_text(cell["text"] or "")
                out.append(f"\\pard\\s1\\intbl{cell['align']}\\fi0\\li0\\f0\\fs24 "
                           + content + r"\cell")
                out.extend([r"\cell"] * (cell["cs"] - 1))
            out.append(r"\row")
            return "".join(out)

        parts = [
            r"{\rtf1\ansi\ansicpg936\deff0\uc1",
            r"{\fonttbl{\f0\fnil\fcharset134 Microsoft YaHei UI;}}",
            # 自定义段落样式：首行不缩进 + 小四，避免套用文档"正文"的"首行缩进 2 字符"
            r"{\stylesheet{\s1\sbasedon0\ql\fi0\li0\f0\fs24\sb0\sa0 表格文字;}}",
            r"\pard\s1\ql\fi0\li0\f0\fs24\b " + _rtf_text(self.title) + r"\b0\par",
        ]
        parts.extend(emit_row(cells) for cells in rows)
        if notes:
            for note in notes:
                parts.append(r"\pard\s1\ql\fi0\li0\f0\fs24 " + _rtf_text("备注：" + note) + r"\par")
        parts.append("}")
        return "".join(parts)

    def to_html(self, notes: Optional[Sequence[str]] = None) -> str:
        """HTML 表格：粘进 Word 是真表格、小四号、首行不缩进。"""
        n = len(self.header_rows[0])
        rows_html: List[str] = []

        for row_index in (0, 1):
            cells, col = [], 0
            while col < n:
                hit = next((sp for sp in self.spans
                            if sp[0] == row_index and sp[1] == col), None)
                if hit:
                    _r, _c, row_span, col_span = hit
                    cells.append(
                        f'<th rowspan="{row_span}" colspan="{col_span}">'
                        f'<p {_TC}>{self.header_rows[row_index][col]}</p></th>')
                    col += col_span
                    continue
                covered = any(sp[0] < row_index
                              and sp[1] <= col < sp[1] + sp[3]
                              and row_index < sp[0] + sp[2] for sp in self.spans)
                if not covered:
                    cells.append(f'<th><p {_TC}>'
                                 f'{self.header_rows[row_index][col]}</p></th>')
                col += 1
            rows_html.append("<tr>" + "".join(cells) + "</tr>")

        for row in self.body_matrix():
            cells = []
            for index, text in enumerate(row):
                para = _TC_LEFT if index == 1 else _TC
                cells.append(f'<td><p {para}>{text or "&nbsp;"}</p></td>')
            rows_html.append("<tr>" + "".join(cells) + "</tr>")

        parts = [
            '<html><head><meta charset="utf-8">', _HEAD_STYLE, "</head><body>",
            f'<p {_TT_BOLD}>{self.title}</p>',
            _TABLE_TAG,
            *rows_html,
            "</table>",
        ]
        if notes:
            parts.append(f'<p {_TT}>')
            parts.extend(f"备注：{note}<br/>" for note in notes)
            parts.append("</p>")
        parts.append("</body></html>")
        return "".join(parts)

    def to_docx(self, path: str, notes: Optional[Sequence[str]] = None) -> None:
        """写一个真正的 .docx：小四(12pt)、首行不缩进、带合并表头的表格。

        Word 粘贴 HTML/RTF 时会套用目标文档"正文"样式的首行缩进，从剪贴板压不住；
        生成 docx 则是直接写死段落属性，打开/复制都不会变形。
        """
        import zipfile

        def run(text: str, bold: bool = False, size: int = 24) -> str:
            b = "<w:b/>" if bold else ""
            return ('<w:r><w:rPr>' + b +
                    f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/></w:rPr>'
                    f'<w:t xml:space="preserve">{_xml_escape(text)}</w:t></w:r>')

        def para(text: str, align: str = "center", bold: bool = False) -> str:
            return ('<w:p><w:pPr>'
                    '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>'
                    '<w:ind w:left="0" w:firstLine="0"/>'
                    f'<w:jc w:val="{align}"/></w:pPr>' + run(text, bold) + '</w:p>')

        n = len(self.header_rows[0])

        def span_at(row: int, col: int):
            for sp in self.spans:
                if sp[0] == row and sp[1] == col:
                    return sp
            return None

        def v_covered(row: int, col: int) -> bool:
            return any(sp[0] < row and sp[1] <= col < sp[1] + sp[3]
                       and row < sp[0] + sp[2] for sp in self.spans)

        specs: List[List[dict]] = []
        for row_index in (0, 1):
            cells, col = [], 0
            while col < n:
                sp = span_at(row_index, col)
                if sp:
                    _r, _c, row_span, col_span = sp
                    cells.append(dict(text=self.header_rows[row_index][col],
                                      cs=col_span, v_first=row_span > 1,
                                      v_cont=False, align="center", bold=True))
                    col += col_span
                    continue
                cells.append(dict(text="" if v_covered(row_index, col)
                                  else self.header_rows[row_index][col],
                                  cs=1, v_first=False,
                                  v_cont=v_covered(row_index, col),
                                  align="center", bold=True))
                col += 1
            specs.append(cells)

        for body in self.body_matrix():
            specs.append([dict(text=body[i], cs=1, v_first=False, v_cont=False,
                               align="left" if i == 1 else "center", bold=False)
                          for i in range(n)])

        rows_xml = []
        for cells in specs:
            cells_xml = []
            for cell in cells:
                props = ['<w:tcW w:w="0" w:type="auto"/>',
                         '<w:vAlign w:val="center"/>']
                if cell["cs"] > 1:
                    props.append(f'<w:gridSpan w:val="{cell["cs"]}"/>')
                if cell["v_first"]:
                    props.append('<w:vMerge w:val="restart"/>')
                elif cell["v_cont"]:
                    props.append('<w:vMerge/>')
                text = "" if cell["v_cont"] else (cell["text"] or "")
                cells_xml.append('<w:tc><w:tcPr>' + "".join(props) + '</w:tcPr>'
                                 + para(text, cell["align"], cell["bold"]) + '</w:tc>')
            rows_xml.append('<w:tr><w:trPr><w:cantSplit/></w:trPr>'
                            + "".join(cells_xml) + '</w:tr>')

        def border(side: str) -> str:
            return (f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="000000"/>')

        grid = "".join('<w:gridCol w:w="%d"/>' % (9000 // n) for _ in range(n))
        table = ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>'
                 + "".join(border(side) for side in ("top", "left", "bottom", "right",
                                                     "insideH", "insideV"))
                 + '</w:tblBorders><w:tblCellMar>'
                 '<w:top w:w="30" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
                 '<w:bottom w:w="30" w:type="dxa"/><w:right w:w="80" w:type="dxa"/>'
                 '</w:tblCellMar></w:tblPr>'
                 f'<w:tblGrid>{grid}</w:tblGrid>' + "".join(rows_xml) + '</w:tbl>')

        body_parts = [para(self.title, "left", bold=True), table]
        for note in (notes or []):
            body_parts.append(para("备注：" + note, "left"))

        document = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body>' + "".join(body_parts) +
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
            '</w:body></w:document>')

        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '</Types>')
        rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')

        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", content_types)
            zf.writestr("_rels/.rels", rels)
            zf.writestr("word/document.xml", document)

    def markdown(self) -> str:
        lines = ["| " + " | ".join(self.headers) + " |",
                 "|" + "|".join(["---"] * len(self.headers)) + "|"]
        for row in self.body_matrix():
            lines.append("| " + " | ".join(row) + " |")
        return "\n".join(lines)

    def to_csv(self, path: str, encoding: str = "utf-8-sig") -> None:
        import csv

        with open(path, "w", newline="", encoding=encoding) as fh:
            writer = csv.writer(fh)
            writer.writerow(self.headers)
            writer.writerows(self.body_matrix())

    def __len__(self) -> int:
        return len(self.rows)

    # -- 显示 ---------------------------------------------------------------
    def __str__(self) -> str:
        all_rows = [list(r) for r in self.header_rows] + self.body_matrix()
        widths = [max(_disp(row[i]) for row in all_rows) for i in range(len(all_rows[0]))]

        def render(items) -> str:
            cells = [
                " " + text + " " * (widths[i] + 1 - _disp(text))
                for i, text in enumerate(items)
            ]
            return "│" + "│".join(cells) + "│"

        def border(left: str, mid: str, right: str) -> str:
            return left + mid.join("─" * (w + 2) for w in widths) + right

        out = [self.title, border("┌", "┬", "┐"), render(self.header_rows[0]),
               border("├", "┼", "┤"),
               render(self.header_rows[1]),
               border("├", "┼", "┤")]
        for row in self.body_matrix():
            out.append(render(row))
        out.append(border("└", "┴", "┘"))
        if self.notes:
            out.append("")
            out.extend(f"注：{n}" for n in self.notes)
        return "\n".join(out)


def _disp(text: str) -> int:
    """显示宽度：中日韩全角字符算 2。"""
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


# ---------------------------------------------------------------------------
# 组装
# ---------------------------------------------------------------------------
def _group_columns(cols: List[Column]) -> Tuple[List[Tuple[str, List[str]]], List[Column]]:
    """按电压分组，组内"户内"在前、"户外"在后（与设计说明的表一致）。"""
    order: List[float] = []
    buckets = {}
    for col in cols:
        kv = _kv(col)
        if kv not in buckets:
            buckets[kv] = []
            order.append(kv)
        buckets[kv].append(col)

    groups: List[Tuple[str, List[str]]] = []
    ordered: List[Column] = []
    for kv in order:
        members = sorted(buckets[kv], key=lambda c: (0 if c.indoor else 1,
                                                     str(c.voltage)))
        labels = [c.short_label for c in members]
        if len(set(labels)) != len(labels):      # 同一电压两种接地方式，补 J/N
            labels = [f"{c.short_label}"
                      f"({core._parse_voltage(c.voltage, c.grounding)[1]})"
                      for c in members]
        group_label = members[0].custom_label or f"{kv:g}kV"
        groups.append((group_label, labels))
        ordered.extend(members)
    return groups, ordered


def build_tables(
    altitude_m: int,
    columns: Sequence[ColumnSpec],
    *,
    round_to: int = core.DEFAULT_ROUND_TO,
    max_altitude: int = core.DEFAULT_MAX_ALTITUDE,
) -> List[Table]:
    """输入海拔 + 若干列，输出表（DL/T 主表在前，0.4kV 单独表在后）。

    >>> tabs = build_tables(3000, ["110J", "35", "35户内"])
    >>> tabs[0].rows[0]
    ('A1', '带电部分至接地部分', [470, 1150, 355])   # 列已按 户内/户外 排好
    """
    cols = [parse_column(c) for c in columns]
    if not cols:
        raise ValueError("至少要有一个电压等级")

    dlt_cols = [c for c in cols if c.scheme == "dlt"]
    gb_cols = [c for c in cols if c.scheme == "gb"]

    tables: List[Table] = []
    if dlt_cols:
        groups, ordered = _group_columns(dlt_cols)
        tables.append(_build_dlt_table(altitude_m, ordered, groups,
                                       round_to, max_altitude))
    if gb_cols:
        groups, ordered = _group_columns(gb_cols)
        tables.append(_build_gb_table(altitude_m, ordered, groups,
                                      round_to, max_altitude))
    return tables


def _build_dlt_table(
    altitude_m: int,
    cols: List[Column],
    groups: List[Tuple[str, List[str]]],
    round_to: int,
    max_altitude: int,
) -> Table:
    results = [
        core.compute(c.voltage, altitude_m, c.indoor, grounding=c.grounding,
                     round_to=round_to, max_altitude=max_altitude)
        for c in cols
    ]

    rows_def = list(T.TABLE_ROWS)
    if any(_kv(c) >= 750 for c in cols):
        rows_def.insert(1, T.UHV_TABLE_ROW)          # 750kV 多一行 A″1
    if any(c.indoor for c in cols):
        rows_def.append(T.E_TABLE_ROW)               # 有屋内列才出 E 行

    rows = [
        (symbol, scope, [r.value(key) for r in results])
        for key, symbol, scope in rows_def
    ]
    return Table(
        title=f"配电装置修正后安全净距  单位：mm（海拔 {altitude_m}m）",
        groups=groups,
        rows=rows,
        scheme="dlt",
        altitude_m=int(altitude_m),
        columns=cols,
        results=results,
        notes=_collect_notes(cols, results),
    )


def _build_gb_table(
    altitude_m: int,
    cols: List[Column],
    groups: List[Tuple[str, List[str]]],
    round_to: int,
    max_altitude: int,
) -> Table:
    """0.4kV：GB 50053 的行项目自成一张表（行数随屋内/屋外不同）。"""
    results = [
        core.compute(c.voltage, altitude_m, c.indoor, grounding=c.grounding,
                     round_to=round_to, max_altitude=max_altitude)
        for c in cols
    ]
    rows = []
    for key, symbol, scope in T.GB_ROW_ORDER:
        values = [r.value(key) for r in results]
        if all(v is None for v in values):
            continue
        rows.append((symbol, scope, values))
    return Table(
        title=f"0.4kV 配电装置修正后最小电气安全净距  单位：mm（海拔 {altitude_m}m）",
        groups=groups,
        rows=rows,
        scheme="gb",
        altitude_m=int(altitude_m),
        columns=cols,
        results=results,
        notes=_collect_notes(cols, results),
    )


def _collect_notes(cols: List[Column], results: List[core.Result]) -> List[str]:
    """把各列的 warnings 汇总；同一句在每列都出现时只保留一条。"""
    per_column = [list(r.warnings) for r in results]
    common = set(per_column[0]) if per_column else set()
    for warnings in per_column[1:]:
        common &= set(warnings)

    notes: List[str] = []
    for w in per_column[0] if per_column else []:
        if w in common:
            notes.append(w)
    for col, warnings in zip(cols, per_column):
        for w in warnings:
            if w in common:
                continue
            notes.append(f"{col.label}：{w}")
    return notes
