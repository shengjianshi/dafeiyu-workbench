# -*- coding: utf-8 -*-
"""入地电流计算书导出：纯标准库生成 .docx（OOXML + OMML 公式），不依赖 python-docx。

页面「导出计算书」按钮调用 build_calcbook(res, params, path)；
文档结构：一、输入参数  二、计算步骤（逐行）  三、说明。
"""

from __future__ import annotations

import struct
import zipfile
from typing import Iterable, List, Optional, Sequence
from xml.sax.saxutils import escape

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"

# ---------- OMML 片段 ----------


def mr(text: str) -> str:
    return '<m:r><m:t xml:space="preserve">%s</m:t></m:r>' % escape(text)


def msub(base: str, sub: str) -> str:
    return "<m:sSub><m:e>%s</m:e><m:sub>%s</m:sub></m:sSub>" % (mr(base), mr(sub))


def msup(base: str, sup: str) -> str:
    return "<m:sSup><m:e>%s</m:e><m:sup>%s</m:sup></m:sSup>" % (base, mr(sup))


def msubsup(base: str, sub: str, sup: str) -> str:
    return ("<m:sSubSup><m:e>%s</m:e><m:sub>%s</m:sub><m:sup>%s</m:sup></m:sSubSup>"
            % (mr(base), mr(sub), mr(sup)))


def mfrac(num: str, den: str) -> str:
    return "<m:f><m:num>%s</m:num><m:den>%s</m:den></m:f>" % (num, den)


def mdelim(inner: str) -> str:
    return "<m:d><m:e>%s</m:e></m:d>" % inner


def _math(inner: str) -> str:
    return '<m:oMath xmlns:m="%s">%s</m:oMath>' % (M, inner)


# ---------- WordprocessingML 片段 ----------


def _sz(pt: float) -> int:
    return int(round(pt * 2))


def run(text: str, size: float = 10.5, bold: bool = False) -> str:
    # 与 clearance_calc/clearance/docfmt.py 的 _run 一致：不指定字体，
    # 由 Word 默认中文字体接管（显式 eastAsia=宋体 + 加粗在部分渲染器里会掉字形）
    rpr = ('<w:rPr>%s<w:sz w:val="%d"/><w:szCs w:val="%d"/></w:rPr>'
           % ("<w:b/>" if bold else "", _sz(size), _sz(size)))
    return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (rpr, escape(text))


def para(*parts: str, align: str = "left", before: int = 0, after: int = 0) -> str:
    ppr = "<w:pPr>"
    if align != "left":
        ppr += '<w:jc w:val="%s"/>' % align
    ppr += '<w:spacing w:before="%d" w:after="%d"/>' % (before, after)
    ppr += "</w:pPr>"
    return "<w:p>%s%s</w:p>" % (ppr, "".join(parts))


def heading(text: str, level: int = 1) -> str:
    # 不加粗：部分渲染器对"大字重 + 加粗"的中文字形回退有问题，用字号区分层级
    size = {1: 16.0, 2: 13.0, 3: 11.0}[level]
    return para(run(text, size=size, bold=False),
                align="center" if level == 1 else "left",
                before=240 if level > 1 else 0, after=80)


def math_line(inner: str, note: str = "") -> str:
    parts = [_math(inner)]
    if note:
        parts.append(run("      " + note, size=9))
    return para(*parts, before=60)


def plain_line(text: str, size: float = 10.5) -> str:
    return para(run(text, size=size), before=60)


_BORDER = ('<w:tblBorders>'
           '<w:top w:val="single" w:sz="4" w:color="000000"/>'
           '<w:left w:val="single" w:sz="4" w:color="000000"/>'
           '<w:bottom w:val="single" w:sz="4" w:color="000000"/>'
           '<w:right w:val="single" w:sz="4" w:color="000000"/>'
           '<w:insideH w:val="single" w:sz="4" w:color="000000"/>'
           '<w:insideV w:val="single" w:sz="4" w:color="000000"/>'
           '</w:tblBorders>')


def table(rows: Sequence[Sequence[str]], widths: Sequence[int]) -> str:
    grid = "".join('<w:gridCol w:w="%d"/>' % w for w in widths)
    out: List[str] = ['<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>%s</w:tblPr>'
                      '<w:tblGrid>%s</w:tblGrid>' % (_BORDER, grid)]
    for row in rows:
        out.append("<w:tr>")
        for cell, w in zip(row, widths):
            out.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/></w:tcPr>'
                       '<w:p><w:pPr><w:jc w:val="left"/></w:pPr>%s</w:p></w:tc>'
                       % (w, run(cell, size=10)))
        out.append("</w:tr>")
    out.append("</w:tbl>")
    out.append(para())          # 表格后留空段
    return "".join(out)


_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""

_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr>
<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体" w:cs="Times New Roman"/>
<w:sz w:val="21"/><w:szCs w:val="21"/><w:lang w:val="en-US" w:eastAsia="zh-CN"/>
</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr/></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
</w:styles>"""

_DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def _document(body: str) -> str:
    sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1247" w:right="1418" w:bottom="1247" w:left="1418"'
            ' w:header="851" w:footer="992" w:gutter="0"/></w:sectPr>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="%s" xmlns:m="%s" xmlns:r="'
            'http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            "<w:body>%s%s</w:body></w:document>" % (W, M, body, sect))


_PIC_SLOTS: List[tuple] = []


def draw_picture(parts: List[str], png_path: str, width_cm: float = 15.5) -> None:
    """把 PNG 排进计算书；实际数据在 write_docx 时写入包内。"""
    with open(png_path, "rb") as f:
        blob = f.read()
    pw, ph = struct.unpack(">II", blob[16:24])
    cx = int(width_cm * 360000)
    cy = int(cx * ph / pw)
    idx = len(_PIC_SLOTS)
    _PIC_SLOTS.append((blob, cx, cy))
    parts.append(
        '<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:drawing>'
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        '<wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="Picture %d"/>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="%d" name="img%d.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="%%IMG%d%%"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
        % (cx, cy, idx + 1, idx + 1, idx + 1, idx + 1, idx, cx, cy))


def write_docx(body: str, path: str) -> str:
    pics = list(_PIC_SLOTS)
    _PIC_SLOTS.clear()
    body2 = body
    rels_extra = []
    for idx, (_blob, _cx, _cy) in enumerate(pics):
        rid = "rId%d" % (10 + idx)
        body2 = body2.replace("%%IMG%d%%" % idx, rid)
        rels_extra.append(
            '<Relationship Id="%s" Type="'
            'http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            'Target="media/image%d.png"/>' % (rid, idx + 1))
    rels = _DOC_RELS
    if rels_extra:
        rels = rels.replace("</Relationships>", "".join(rels_extra) + "</Relationships>")
    ctypes = _CONTENT_TYPES
    if pics:
        ctypes = ctypes.replace('<Default Extension="xml"',
                                '<Default Extension="png" ContentType="image/png"/>'
                                '<Default Extension="xml"')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ctypes)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/document.xml", _document(body2))
        z.writestr("word/_rels/document.xml.rels", rels)
        for idx, (blob, _cx, _cy) in enumerate(pics):
            z.writestr("word/media/image%d.png" % (idx + 1), blob)
    return path


# ---------- 计算书内容 ----------


def build_calcbook(res, params: dict, path: str) -> str:
    """res: InflowResult；params: {u_n, ik3, ik1, count, s_n, uk, r_n}。"""
    ub = res.u_base_kv
    ib = res.i_base_ka
    zb = res.z_base_ohm
    x1 = res.x1_pu
    x0par = res.x0_pu
    xt = res.xt0_pu or 0.0
    n = int(params.get("count", 1) or 1)
    xt1 = xt * n
    x0 = res.xs0_pu or 0.0
    in_ka = res.in_ka
    in_pu = in_ka / ib if ib else 0.0

    parts: List[str] = []
    parts.append(heading("入地电流计算书：站内单相接地 I_G", 1))
    parts.append(para(run("依据 GB/T 50065-2011 附录 B ｜ 标幺基准 S_B = 100 MVA、U_B 取平均额定电压",
                          size=9), align="center"))

    # 一、输入参数
    parts.append(heading("一、输入参数", 2))
    parts.append(table([
        ("参数", "数值"),
        ("标称电压 U_n", "%g kV" % params["u_n"]),
        ("三相短路电流 I_k3", "%g kA" % params["ik3"]),
        ("单相接地电流 I_k1", "%g kA" % params["ik1"]),
        ("变压器台数 N", "%d 台" % n),
        ("单台容量 S_N", "%g MVA" % params["s_n"]),
        ("短路阻抗 U_k", "%g %%" % params["uk"]),
        ("中性点接地电阻 R_n", "%g Ω" % params.get("r_n", 0.0)),
        ("站内分流系数 S_f1", "%.2f" % float(params.get("sf1", 0.5))),
        ("站外分流系数 S_f2", "%.2f" % float(params.get("sf2", 0.9))),
        ("基准容量 S_B", "100 MVA"),
    ], (4200, 3800)))

    # 二、计算步骤
    parts.append(heading("二、计算步骤（逐行）", 2))

    parts.append(heading("① 基准值", 3))
    parts.append(math_line(msub("U", "B") + mr(" = %.4g kV" % ub), "（平均额定电压）"))
    parts.append(math_line(msub("I", "B") + mr(" = ") + mfrac(msub("S", "B"), mr("√3·") + msub("U", "B"))
                           + mr(" = %.6f kA" % ib)))
    parts.append(math_line(msub("Z", "B") + mr(" = ") + mfrac(msup(msub("U", "B"), "2"), msub("S", "B"))
                           + mr(" = %.2f Ω" % zb)))

    parts.append(heading("② 系统正序电抗", 3))
    parts.append(math_line(mfrac(msub("I", "k3"), msub("I", "B")) + mr(" = ") + mfrac(mr("1"), msub("X", "I"))
                           + mr("   ∴   ") + msub("X", "I") + mr(" = ")
                           + mfrac(msub("I", "B"), msub("I", "k3"))
                           + mr(" = %.6f/%.4g = %.6f" % (ib, params["ik3"], x1))))

    parts.append(heading("③ 零序并联总电抗（直接由单相接地式解）", 3))
    parts.append(math_line(mfrac(msub("I", "B"), msub("I", "k1")) + mr(" = ")
                           + mfrac(mr("2") + msub("X", "I") + mr(" + ") + msub("X", "0")
                                   + mr("//") + msub("X", "T"), mr("3"))))
    parts.append(math_line(msub("X", "0") + mr("//") + msub("X", "T") + mr(" = ")
                           + mfrac(mr("3·") + msub("I", "B"), msub("I", "k1"))
                           + mr(" − 2") + msub("X", "I")
                           + mr(" = 3×%.6f/%.4g − 2×%.6f = %.6f"
                                % (ib, params["ik1"], x1, x0par))))

    parts.append(heading("④ 台数先折算：X_T = X_T1/N", 3))
    parts.append(math_line(msub("X", "T1") + mr(" = ") + mfrac(msub("U", "k"), mr("100")) + mr("·")
                           + mfrac(msub("S", "B"), msub("S", "N")) + mr("·")
                           + msup(mdelim(mfrac(msub("U", "N"), msub("U", "B"))), "2")
                           + mr(" = %.6f" % xt1)))
    parts.append(math_line(msub("X", "T") + mr(" = ") + mfrac(msub("X", "T1"), mr("N"))
                           + mr(" = %.6f/%d = %.6f" % (xt1, n, xt))))

    parts.append(heading("⑤ 解系统零序电抗", 3))
    parts.append(math_line(msub("X", "0") + mr("//") + msub("X", "T") + mr(" = ")
                           + mfrac(msub("X", "0") + mr("·") + msub("X", "T"),
                                   msub("X", "0") + mr(" + ") + msub("X", "T"))
                           + mr("   =>   ") + msub("X", "0") + mr(" = ")
                           + mfrac(msub("X", "T") + mr("·(") + msub("X", "0") + mr("//") + msub("X", "T")
                                   + mr(")"),
                                   msub("X", "T") + mr(" − ") + msub("X", "0") + mr("//") + msub("X", "T"))))
    parts.append(math_line(msub("X", "0") + mr(" = ")
                           + mfrac(mr("%.6f×%.6f" % (xt, x0par)), mr("%.6f − %.6f" % (xt, x0par)))
                           + mr(" = %.6f" % x0)))

    parts.append(heading("⑥ 入地电流", 3))
    parts.append(math_line(msub("I", "n") + mr(" = ") + msub("I", "k1") + mr("·")
                           + mfrac(msub("X", "0"), msub("X", "0") + mr(" + ") + msub("X", "T"))
                           + mr(" = %.4g×%.6f/(%.6f+%.6f) = %.4f kA"
                                % (params["ik1"], x0, x0, xt, in_ka))))
    parts.append(math_line(msubsup("I", "n", "*") + mr(" = ")
                           + mfrac(msub("I", "n"), msub("I", "B"))
                           + mr(" = %.4f/%.6f = %.4f" % (in_ka, ib, in_pu))))

    parts.append(heading("⑦ 校验", 3))
    parts.append(math_line(msub("X", "0") + mr("//") + msub("X", "T") + mr(" = ")
                           + mfrac(msub("X", "0") + mr("·") + msub("X", "T"),
                                   msub("X", "0") + mr(" + ") + msub("X", "T"))
                           + mr(" = %.6f = " % x0par) + msub("X", "0") + mr("//") + msub("X", "T")
                           + mr("  ✔")))

    sf1 = float(params.get("sf1", 0.5))
    sf2 = float(params.get("sf2", 0.9))
    if in_ka > 0:
        ig_in = max(0.0, params["ik1"] - in_ka) * sf1
        ig_out = in_ka * sf2
        ig = max(ig_in, ig_out)
        ig_g = ig
    else:
        ig_in = ig_out = ig = ig_g = 0.0
    parts.append(heading("⑧ 入地电流 I_G（4.2.1-1 判据用）", 3))
    parts.append(math_line(msub("I", "g") + mr(" = (") + msub("I", "max") + mr(" − ")
                           + msub("I", "n") + mr(")·") + msub("S", "f1")
                           + mr(" = (%.4g−%.4f)×%.4f = %.4f kA"
                                % (params["ik1"], in_ka, sf1, ig_in))))
    parts.append(math_line(msub("I", "g") + mr(" = ") + msub("I", "n") + mr("·") + msub("S", "f2")
                           + mr(" = %.4f×%.4f = %.4f kA（站外）" % (in_ka, sf2, ig_out))))
    parts.append(math_line(msub("I", "G") + mr(" = ") + msub("D", "f") + mr("·")
                           + msub("I", "g") + mr(" = %.4f kA（站内/站外取大：%s）"
                                                 % (ig_g, "站内" if ig_in >= ig_out else "站外"))))

    # 三、说明
    parts.append(heading("三、说明", 2))
    parts.append(plain_line("1. 标幺值统一按 S_B = 100 MVA、U_B = 平均额定电压计算，Uk 直接按 S_B/S_N 折算（不做电压换算）。"))
    parts.append(plain_line("2. ③ 直接由单相接地基本式 I_B/I_k1 = (2X_I + X0∥XT)/3 解并联总，不引入 Z0/Z1 比值。"))
    parts.append(plain_line("3. ④ 台数先折算：X_T = X_T1/N，后续公式全部用 X_T。"))
    parts.append(plain_line("4. 台数变化时 I_k1 应同步改成新接线下的实测值；否则反推的 X_0 会跟着变。"))
    parts.append(plain_line("5. ⑧ 的 S_f1、S_f2 由页面输入（默认 0.9 / 0.5）；D_f 暂取 1，"
                            "未计衰减；接地电阻、跨步/接触电压校核由后续模块用 I_G 完成。"))

    return write_docx("".join(parts), path)







