# -*- coding: utf-8 -*-
"""接地网平面图 CAD 导出（接地设计页的「导出接地图」用）。

- 底：``cad_standard/标注模板.dxf``（标准模板的 DXF 读出：文字/标注/多行引线样式、块、线型都在）
- 接地特色（只在这个图的实体上）：
  * 文字高 ×5：图名 3500 / 正文 1750 / 图例标题 2250 / 图例名 1500（位置照主人那版）
  * 尺寸：每个 DIMENSION 加对象级替代 dimscale=500, dimlfac=0.001, dimdec=1, dimzin=0
  * 多行引线：字高 1750；行距比例 0.685714…（字高 1750 → 行间距 2000）
  * 主图块 ×2，图例块 ×3
- 图形来自页面快照 ``_last``：layout / deep / ion_plan / 等。

⚠️ 需要 ``ezdxf``（开发环境有；打包若带此功能需把 numpy + ezdxf 打进包）。
⚠️ DXF→DWG 保存（accoreconsole SAVEAS）会把 MLEADER 行距比例打回 1.0 —— 若用户要 DWG，
   得再在 AutoCAD 里用 COM 设 ``TextLineSpacingDistance = 2000``（字高 1750 时）。
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

import ezdxf
from ezdxf.math import Vec2

from grounding import design as gd

#: 接地特色（只用于接地网平面图；不写回标准模板）
TXT_TITLE_H = 3500.0
TXT_BODY_H = 1750.0
TXT_LEGEND_H = 2250.0
TXT_LEGEND_LABEL_H = 1500.0
DIM_OVERRIDE = {"dimzin": 0, "dimdec": 1, "dimlfac": 0.001, "dimscale": 500.0}
LEADER_CHAR_HEIGHT = 1750.0
LEADER_LINE_SPACING_FACTOR = 0.6857142857142858  # 400 / (350*5/3)；字高 1750 → 行间距 2000
MAIN_BLOCK_SCALE = 2.0
LEGEND_BLOCK_SCALE = 3.0
INSPECTION_WELLS = 2
INSPECTION_LABEL = "接地检查井"


def _template_path() -> Path:
    return Path(__file__).resolve().parent / "cad_standard" / "标注模板.dxf"


def _span_summary(spans) -> str:
    """跨长序列 → '6 m×6 + 8 m×2' 摘要（同页面 _span_summary）。"""
    cnt = {}
    for s in spans:
        k = round(float(s), 3)
        cnt[k] = cnt.get(k, 0) + 1
    return " + ".join("%g m×%d" % (k, cnt[k]) for k in sorted(cnt))


def _ionic_positions(rods_m, count: int):
    """在「边上优先」的电极位里，均匀地挑 count 根做离子接地棒。"""
    n = len(rods_m)
    if count <= 0:
        return [], list(rods_m)
    if count >= n:
        return list(rods_m), []
    idx = {int(i * n // count) for i in range(count)}
    ionic = [p for i, p in enumerate(rods_m) if i in idx]
    normal = [p for i, p in enumerate(rods_m) if i not in idx]
    return ionic, normal


def _inspection_well_positions(layout, xs, ys):
    """接地检查井 2 座：放在导体线上、不在交点（两根最外竖线的端跨跨中，对角）。"""
    if len(xs) < 3 or len(ys) < 3:
        return []
    p1 = (xs[1], (ys[0] + ys[1]) / 2.0)
    p2 = (xs[-2], (ys[-2] + ys[-1]) / 2.0)
    return [p1, p2]


def build_grounding_plan_dxf(last: dict, out_path) -> Path:
    """按接地设计页快照 ``last`` 生成接地网平面图 DXF，写到 ``out_path``。返回 Path。"""
    # ---- 取数（全部 mm） ------------------------------------------------
    MM = 1000.0
    layout = last["layout"]
    L = float(layout.length_m) * MM
    W = float(layout.width_m) * MM
    r = float(layout.corner_radius_m) * MM
    xs = [0.0]
    for s in layout.spans_x:
        xs.append(xs[-1] + float(s) * MM)
    ys = [0.0]
    for s in layout.spans_y:
        ys.append(ys[-1] + float(s) * MM)

    deep = last.get("deep")
    deep_pos_m = list(deep.positions) if deep is not None else []
    if last.get("ion"):
        ion_plan = last.get("ion_plan")
        n_ion = int(getattr(ion_plan, "replaced", 0) or 0)
    else:
        n_ion = 0

    rods_m = list(gd.vertical_electrode_positions(layout, gd.DEFAULT_FILL, deep_pos_m))
    ions_m, vers_m = _ionic_positions(rods_m, n_ion)
    wells_mm = _inspection_well_positions(layout, xs, ys)

    # ---- 读标准模板（样式 / 块 / 线型 全在），清掉它的样本 -------------------
    doc = ezdxf.readfile(str(_template_path()))
    doc.header["$LTSCALE"] = 1.0
    doc.header["$CELTSCALE"] = 1.0
    msp = doc.modelspace()
    for e in list(msp):
        msp.delete_entity(e)

    GRID = {"linetype": "接地线", "color": 6}
    S2 = {"xscale": MAIN_BLOCK_SCALE, "yscale": MAIN_BLOCK_SCALE, "zscale": MAIN_BLOCK_SCALE}
    S3 = {"xscale": LEGEND_BLOCK_SCALE, "yscale": LEGEND_BLOCK_SCALE, "zscale": LEGEND_BLOCK_SCALE}

    # ---- 站界（围墙虚线）+ 圆角外缘 + 内部导体 ----------------------------
    msp.add_lwpolyline([(-1000, -1000), (L + 1000, -1000), (L + 1000, W + 1000), (-1000, W + 1000)],
                       close=True, dxfattribs={"linetype": "HIDDEN", "color": 8})
    bulge = math.tan(math.radians(90.0) / 4.0)
    edge_pts = [
        (r, 0, 0), (L - r, 0, bulge), (L, r, 0), (L, W - r, bulge),
        (L - r, W, 0), (r, W, bulge), (0, W - r, 0), (0, r, bulge),
    ]
    if r > 0:
        msp.add_lwpolyline(edge_pts, format="xyb", close=True, dxfattribs=GRID)
    else:
        msp.add_lwpolyline([(0, 0), (L, 0), (L, W), (0, W)], close=True, dxfattribs=GRID)
    for x in xs[1:-1]:
        msp.add_line((x, 0), (x, W), dxfattribs=GRID)
    for y in ys[1:-1]:
        msp.add_line((0, y), (L, y), dxfattribs=GRID)

    # ---- 主图块（全部 ×2） -----------------------------------------------
    for x, y in vers_m:
        msp.add_blockref("垂直接地极", (x * MM, y * MM), dxfattribs=S2)
    for x, y in ions_m:
        msp.add_blockref("离子接地极", (x * MM, y * MM), dxfattribs=S2)
    for x, y in deep_pos_m:
        msp.add_blockref("接地深井", (x * MM, y * MM), dxfattribs=S2)
    for x, y in wells_mm:
        msp.add_blockref(INSPECTION_LABEL, (x, y), dxfattribs=S2)

    # ---- 尺寸（接地特色：对象级替代） -------------------------------------
    ds = "seikentsukaiNB"
    for i in range(len(xs) - 1):
        mid = (xs[i] + xs[i + 1]) / 2.0
        d = msp.add_linear_dim(base=(mid, -2600), p1=(xs[i], 0), p2=(xs[i + 1], 0),
                               dimstyle=ds, angle=0, override=DIM_OVERRIDE)
        d.render()
    for j in range(len(ys) - 1):
        mid = (ys[j] + ys[j + 1]) / 2.0
        d = msp.add_linear_dim(base=(-2600, mid), p1=(0, ys[j]), p2=(0, ys[j + 1]),
                               dimstyle=ds, angle=90, override=DIM_OVERRIDE)
        d.render()
    d = msp.add_linear_dim(base=(L / 2.0, -5600), p1=(0, 0), p2=(L, 0),
                           dimstyle=ds, angle=0, override=DIM_OVERRIDE)
    d.render()
    d = msp.add_linear_dim(base=(-5600, W / 2.0), p1=(0, 0), p2=(0, W),
                           dimstyle=ds, angle=90, override=DIM_OVERRIDE)
    d.render()

    # ---- 文字（接地特色字高 / 位置） --------------------------------------
    def put(text, x, y, h):
        t = msp.add_text(text, dxfattribs={"height": h, "style": "JJB_TXT", "color": 256})
        t.set_placement((x, y))
        return t

    n_deep = int(getattr(deep, "count", 0) or 0) if deep is not None else 0
    put("接地网平面布置图", 0, 69000, TXT_TITLE_H)
    mx = layout.margin_x_m if hasattr(layout, "margin_x_m") else 0.0
    my = layout.margin_y_m if hasattr(layout, "margin_y_m") else mx
    margin_txt = ("四周留边 %.1f m" % mx) if abs(mx - my) < 1e-9 else ("四周留边 %.1f / %.1f m" % (mx, my))
    put("站房 %g×%g m ｜ %s ｜ 网格内净 %g×%g m ｜ 倒角 R=%g m"
        % (layout.station_length_m if hasattr(layout, "station_length_m") else last.get("L", 0),
           layout.station_width_m if hasattr(layout, "station_width_m") else last.get("W", 0),
           margin_txt, layout.length_m, layout.width_m, layout.corner_radius_m),
        0, 59000, TXT_BODY_H)
    put("跨：长向 %s；宽向 %s ｜ 水平导体 %.2f m"
        % (_span_summary(layout.spans_x), _span_summary(layout.spans_y), layout.total_length_m),
        0, 56000, TXT_BODY_H)
    parts = ["垂直接地极 %d 根" % len(vers_m), "离子接地棒 %d 根" % len(ions_m)]
    if deep is not None:
        parts.append("接地深井 %d 口 ×%.0f m（ρ₂=%g Ω·m）"
                     % (n_deep, float(getattr(deep, "depth_m", 0.0) or 0), last.get("rho2_in", 0)))
    else:
        parts.append("接地深井 0 口")
    parts.append("接地检查井 %d 座" % len(wells_mm))
    put(" ｜ ".join(parts), 0, 53000, TXT_BODY_H)

    # 图例（块 ×3，位置照主人版）
    put("图例", -7080, -5916, TXT_LEGEND_H)
    legend = [
        ("垂直接地极", -4580, -80, "垂直接地极（%d 根）" % len(vers_m)),
        ("离子接地极", 17257, 21757, "离子接地棒（%d 根）" % len(ions_m)),
        ("接地检查井", 39151, 43651, "接地检查井（%d 座）" % len(wells_mm)),
        ("接地深井", 57378, 61878, "接地深井（%d 口）" % n_deep),
    ]
    for name, lx, tx, label in legend:
        msp.add_blockref(name, (lx, -10416), dxfattribs=S3)
        put(label, tx, -11666, TXT_LEGEND_LABEL_H)

    # ---- 多行引线（字高 1750，行距 0.685714…） ---------------------------
    def mleader(text, target, seg):
        b = msp.add_multileader_mtext(style="seikentsukaiNB")
        b.set_content(text, char_height=LEADER_CHAR_HEIGHT)
        b.quick_leader(text, target=Vec2(target), segment1=Vec2(seg), segment2=Vec2(0, 0))
        e = b.multileader
        e.dxf.text_left_attachment_type = 6
        e.dxf.text_right_attachment_type = 6
        e.context.left_attachment = 6
        e.context.right_attachment = 6
        # DXF 里先写上行距比例（DXF→DWG 会被 AutoCAD 打回 1.0，另见模块 docstring）
        e.context.mtext.line_spacing_factor = LEADER_LINE_SPACING_FACTOR
        return e

    # 引线文字摆在主图右侧（x = L + 6000），从上往下排
    notes = []
    if vers_m:
        notes.append(("垂直接地极 %d 根\\P（边上优先，避开井位）" % len(vers_m), (vers_m[0][0] * MM, vers_m[0][1] * MM)))
    if ions_m:
        notes.append(("离子接地棒 %d 根\\P（换 %d/%d 根）" % (len(ions_m), len(ions_m), len(rods_m)),
                      (ions_m[0][0] * MM, ions_m[0][1] * MM)))
    if deep is not None and deep_pos_m:
        notes.append(("接地深井 %d 口 ×%.0f m\\P（H=%g m，ρ₂=%g Ω·m）"
                      % (n_deep, float(getattr(deep, "depth_m", 0.0) or 0),
                         last.get("h2_in", 0), last.get("rho2_in", 0)),
                      (deep_pos_m[0][0] * MM, deep_pos_m[0][1] * MM)))
    if wells_mm:
        notes.append(("接地检查井 %d 座\\P（在导体线上，不在交点）" % len(wells_mm), wells_mm[0]))
    y_fracs = [0.24, 0.44, 0.65, 0.86]
    for i, (txt, tgt) in enumerate(notes[:4]):
        ty = W * y_fracs[i]
        mleader(txt, tgt, (L + 6000 - tgt[0], ty - tgt[1]))

    out = Path(out_path)
    doc.saveas(str(out))
    return out


__all__ = ["build_grounding_plan_dxf", "LEADER_LINE_SPACING_FACTOR"]
