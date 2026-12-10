"""表格导出：HTML / DOCX（纯标准库，不依赖 Qt）。

**全项目只有这一份实现**：
- `clearance_calc` 的表格对象调用它
- `insulation_page` / 以后的接地模块也调用它

一个 sheet 用 dict 描述：

    {
        "title": "配电装置修正后安全净距",   # 文档里的大标题
        "header_rows": [["符号", "适用范围", "110kV"], ["", "", "户内"]],
        "spans": [(0, 2, 1, 2), ...],          # (行, 列, 行跨度, 列跨度)，行号含表头
        "body": [["A1", "带电部分至接地部分", "1090"], ...],
        "notes": ["海拔 3000m", ...],
    }

`spans` 里的行号按整张表算（表头 0 开始，正文接在后面），
纵向合并会在 Word 里生成 `vMerge`。
"""
from __future__ import annotations

import zipfile
from typing import Dict, List, Optional, Sequence

# 小四(12pt) = 24 半磅；Word 默认首行缩进靠段落属性压掉
_FONT_HALF_PT = 24


def _xml_escape(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _run(text: str, bold: bool = False, size: int = _FONT_HALF_PT) -> str:
    b = "<w:b/>" if bold else ""
    return ('<w:r><w:rPr>' + b +
            f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/></w:rPr>'
            f'<w:t xml:space="preserve">{_xml_escape(text)}</w:t></w:r>')


def _para(text: str, align: str = "center", bold: bool = False) -> str:
    return ('<w:p><w:pPr>'
            '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>'
            '<w:ind w:left="0" w:firstLine="0"/>'
            f'<w:jc w:val="{align}"/></w:pPr>' + _run(text, bold) + '</w:p>')


def _span_at(spans: Sequence[tuple], row: int, col: int):
    for sp in spans:
        if sp[0] == row and sp[1] == col:
            return sp
    return None


def _v_covered(spans: Sequence[tuple], row: int, col: int) -> bool:
    return any(sp[0] < row and sp[1] <= col < sp[1] + sp[3]
               and row < sp[0] + sp[2] for sp in spans)


def _cell(text: str, col_span: int = 1, v_first: bool = False,
          v_cont: bool = False, align: str = "center", bold: bool = False) -> str:
    props = ['<w:tcW w:w="0" w:type="auto"/>', '<w:vAlign w:val="center"/>']
    if col_span > 1:
        props.append(f'<w:gridSpan w:val="{col_span}"/>')
    if v_first:
        props.append('<w:vMerge w:val="restart"/>')
    elif v_cont:
        props.append('<w:vMerge/>')
    body = "" if v_cont else (text or "")
    return ('<w:tc><w:tcPr>' + "".join(props) + '</w:tcPr>'
            + _para(body, align, bold) + '</w:tc>')


def _sheet_rows(sheet: Dict) -> List[List[str]]:
    """把 sheet 展开成「每行每格都带合并信息」的规格表。"""
    header_rows = [list(r) for r in sheet["header_rows"]]
    body = [list(r) for r in sheet.get("body", [])]
    spans = list(sheet.get("spans", []))
    header_n = len(header_rows)
    ncols = len(header_rows[0]) if header_rows else (len(body[0]) if body else 0)

    specs: List[List[dict]] = []
    for row_index, row in enumerate(header_rows):
        cells, col = [], 0
        while col < ncols:
            sp = _span_at(spans, row_index, col)
            if sp:
                _r, _c, row_span, col_span = sp
                cells.append(dict(text=row[col], cs=col_span, v_first=row_span > 1,
                                  v_cont=False, align="center", bold=True))
                col += col_span
                continue
            covered = _v_covered(spans, row_index, col)
            cells.append(dict(text="" if covered else row[col], cs=1,
                              v_first=False, v_cont=covered,
                              align="center", bold=True))
            col += 1
        specs.append(cells)

    for index, row in enumerate(body):
        absolute = header_n + index
        cells = []
        for col in range(ncols):
            sp = _span_at(spans, absolute, col)
            if sp:
                cells.append(dict(text=row[col], cs=sp[3], v_first=sp[2] > 1,
                                  v_cont=False, align="left" if col == 1 else "center",
                                  bold=False))
            else:
                covered = _v_covered(spans, absolute, col)
                cells.append(dict(text="" if covered else row[col], cs=1,
                                  v_first=False, v_cont=covered,
                                  align="left" if col == 1 else "center", bold=False))
        specs.append(cells)
    return specs


def _table_xml(sheet: Dict) -> str:
    specs = _sheet_rows(sheet)
    ncols = len(specs[0]) if specs else 1
    real_cols = max((sum(c["cs"] for c in row) for row in specs), default=ncols)

    rows_xml = []
    for cells in specs:
        cells_xml = "".join(_cell(c["text"], c["cs"], c["v_first"], c["v_cont"],
                                  c["align"], c["bold"]) for c in cells)
        rows_xml.append('<w:tr><w:trPr><w:cantSplit/></w:trPr>' + cells_xml + '</w:tr>')

    def border(side: str) -> str:
        return f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="000000"/>'

    grid = "".join('<w:gridCol w:w="%d"/>' % (9000 // max(1, real_cols))
                   for _ in range(real_cols))
    return ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>'
            + "".join(border(s) for s in ("top", "left", "bottom", "right",
                                          "insideH", "insideV"))
            + '</w:tblBorders><w:tblCellMar>'
            '<w:top w:w="30" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
            '<w:bottom w:w="30" w:type="dxa"/><w:right w:w="80" w:type="dxa"/>'
            '</w:tblCellMar></w:tblPr>'
            f'<w:tblGrid>{grid}</w:tblGrid>' + "".join(rows_xml) + '</w:tbl>')


def write_docx(path: str, sheets: Sequence[Dict]) -> None:
    """把若干张表写成一个 .docx（小四、首行不缩进、带合并表头）。"""
    parts: List[str] = []
    for sheet in sheets:
        parts.append(_para(sheet.get("title", ""), "left", bold=True))
        parts.append(_table_xml(sheet))
        for note in sheet.get("notes", []) or []:
            parts.append(_para("备注：" + note, "left"))

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>' + "".join(parts) +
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


# ---- HTML（粘到 Word 里是真表格）----
# 这些字符串必须与旧实现逐字一致，否则粘进 Word 的排版会变

_HEAD_STYLE = ('<style type="text/css">'
               'p.tc{text-indent:0pt;margin:0pt;}'
               'p.tt{text-indent:0pt;margin:0pt 0pt 6pt 0pt;}'
               '</style>')
_TABLE_TAG = '<table border="1" cellspacing="0" cellpadding="3">'
_TC = 'class="tc" style="font-size:12pt;text-align:center;"'
_TC_LEFT = 'class="tc" style="font-size:12pt;text-align:left;"'
_TT = 'class="tt" style="font-size:12pt;"'
_TT_BOLD = 'class="tt" style="font-size:12pt;font-weight:bold;"'


def render_html(sheet: Dict) -> str:
    """整段 HTML：标题 + 表格 + 备注。粘进 Word 是真表格、小四、首行不缩进。"""
    header_rows = [list(r) for r in sheet["header_rows"]]
    body = [list(r) for r in sheet.get("body", [])]
    spans = list(sheet.get("spans", []))
    ncols = len(header_rows[0]) if header_rows else (len(body[0]) if body else 1)

    rows_html: List[str] = []
    for row_index, row in enumerate(header_rows):
        cells, col = [], 0
        while col < ncols:
            sp = _span_at(spans, row_index, col)
            if sp:
                _r, _c, row_span, col_span = sp
                cells.append(f'<th rowspan="{row_span}" colspan="{col_span}">'
                             f'<p {_TC}>{row[col]}</p></th>')
                col += col_span
                continue
            if not _v_covered(spans, row_index, col):
                cells.append(f'<th><p {_TC}>{row[col]}</p></th>')
            col += 1
        rows_html.append("<tr>" + "".join(cells) + "</tr>")

    for row in body:
        cells = []
        for index, text in enumerate(row):
            para = _TC_LEFT if index == 1 else _TC
            cells.append(f'<td><p {para}>{text or "&nbsp;"}</p></td>')
        rows_html.append("<tr>" + "".join(cells) + "</tr>")

    parts = [
        '<html><head><meta charset="utf-8">', _HEAD_STYLE, "</head><body>",
        f'<p {_TT_BOLD}>{sheet.get("title", "")}</p>',
        _TABLE_TAG,
        *rows_html,
        "</table>",
    ]
    notes = sheet.get("notes") or []
    if notes:
        parts.append(f'<p {_TT}>')
        parts.extend(f"备注：{note}<br/>" for note in notes)
        parts.append("</p>")
    parts.append("</body></html>")
    return "".join(parts)


def render_tsv(sheet: Dict, notes: Optional[Sequence[str]] = None) -> str:
    """纯文本（Tab 分隔），给 Excel / 记事本用。"""
    lines = ["\t".join(row) for row in sheet.get("header_rows", [])]
    lines.extend("\t".join(row) for row in sheet.get("body", []))
    extra = notes if notes is not None else (sheet.get("notes") or [])
    if extra:
        lines.append("")
        lines.extend(f"备注：{n}" for n in extra)
    return "\n".join(lines)
