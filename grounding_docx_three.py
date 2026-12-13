# -*- coding: utf-8 -*-
"""三电压等级（三绕组）计算书：两侧故障并列的反推、零序网、中性点电流与 I_G。"""
from __future__ import annotations

import math
from typing import List, Optional

from grounding.inflow import avg_voltage
from grounding_docx import (
    heading, para, plain_line, run, table, math_line, write_docx,
    draw_picture, mr, msub, msup, msubsup, mfrac,
)


def _fmt(v, dec=4, unit=""):
    if v is None:
        return "∞"
    return ("%.*f%s" % (dec, v, unit))


def _pu_voltages(si, u0_pu, side, avg_v):
    """由短路点零序电压标幺求三节点电压标幺。"""
    if side == "M":
        inner = 1.0 / (1.0 / si.x_l + 1.0 / (si.x_h + si.x0_h))
        u_n0 = u0_pu * inner / (si.x_m + inner)
        u_h0 = u_n0 * si.x0_h / (si.x0_h + si.x_h)
        return u_h0, u_n0, u0_pu
    inner = 1.0 / (1.0 / si.x_l + 1.0 / (si.x_m + si.x0_m))
    u_n0 = u0_pu * inner / (si.x_h + inner)
    u_m0 = u_n0 * si.x0_m / (si.x_m + si.x0_m)
    return u0_pu, u_n0, u_m0


def _branch_pu(si, u_h0, u_n0, u_m0):
    return {
        "i_hv0": (u_n0 - u_h0) / si.x_h,
        "i_mv0": (u_m0 - u_n0) / si.x_m,
        "i_l0": u_n0 / si.x_l,
        "i_sys_h0": u_h0 / si.x0_h,
        "i_sys_m0": u_m0 / si.x0_m,
    }


def build_calcbook_three(si, items, params: dict, path: str,
                         images: Optional[List[str]] = None) -> str:
    """si: SystemImpedance；items: [高压侧, 中压侧] 两套 ThreeInflow；params: 输入参数。"""
    u_h = params["u_h"]
    u_m = params["u_m"]
    u_l = params.get("u_l")
    mode = params.get("mode", "有源")
    sf1 = params.get("sf1", 0.5)
    sf2 = params.get("sf2", 0.9)
    ib_h = params.get("ib_h")
    ib_m = params.get("ib_m")

    by_side = {it.fault_side: it for it in items}
    best = max(items, key=lambda x: x.ig_ground_ka)
    has_m = "M" in by_side
    has_h = "H" in by_side

    def _cell(v, fmt="%+.4f"):
        return fmt % v if v is not None else "—"

    u_ph_h = avg_voltage(u_h) / math.sqrt(3.0)
    u_ph_m = avg_voltage(u_m) / math.sqrt(3.0)
    m_h0 = m_n0 = m_m0 = None
    h_h0 = h_n0 = h_m0 = None
    m_br = h_br = {}
    if has_m:
        m_u0 = by_side["M"].ua0_kv / u_ph_m
        m_h0, m_n0, m_m0 = _pu_voltages(si, m_u0, "M", u_m)
        m_br = _branch_pu(si, m_h0, m_n0, m_m0)
    if has_h:
        h_u0 = by_side["H"].ua0_kv / u_ph_h
        h_h0, h_n0, h_m0 = _pu_voltages(si, h_u0, "H", u_h)
        h_br = _branch_pu(si, h_h0, h_n0, h_m0)

    parts: List[str] = []
    parts.append(heading("接地计算书（三电压等级）：入地电流 I_G", 1))
    parts.append(para(run("依据 GB/T 50065-2011 附录 B 与对称分量法；标幺基准 S_B = 100 MVA",
                          size=9), align="center"))

    # 一、输入
    parts.append(heading("一、输入参数", 2))
    parts.append(table([
        ("参数", "数值"),
        ("电压等级组合", "%g / %g / %g kV" % (u_h, u_m, u_l) if u_l else "%g / %g kV" % (u_h, u_m)),
        ("高压侧 I_k3,H / I_k1,H", "%.2f / %.2f kA" % (params["ik3h"], params["ik1h"])),
        ("中压侧 I_k3,M / I_k1,M", "%.2f / %.2f kA" % (params["ik3m"], params["ik1m"])),
        ("变压器台数 × 容量", "%d × %g MVA" % (params["count"], params["capacity"])),
        ("Uk 高-中 / 高-低 / 中-低", "%.1f / %.1f / %.1f %%" % (params["uk_hm"], params["uk_hl"], params["uk_ml"])),
        ("中压侧电源", "有（4→4 反推）" if mode == "有源" else "无（正序 M 支路断开）"),
        ("分流系数 S_f1 / S_f2", "%.2f / %.2f" % (sf1, sf2)),
    ], (4200, 3800)))

    # 二、反推
    parts.append(heading("二、系统阻抗反推", 2))
    parts.append(plain_line("由两侧三相、单相短路电流反推两侧系统正序、零序标幺电抗："))
    parts.append(table([
        ("量", "标幺"),
        ("X1H", _fmt(None if si.x1_h > 1e8 else si.x1_h, 6)),
        ("X0H", _fmt(None if si.x0_h > 1e8 else si.x0_h, 6)),
        ("X1M", _fmt(None if si.x1_m > 1e8 else si.x1_m, 6)),
        ("X0M", _fmt(None if si.x0_m > 1e8 else si.x0_m, 6)),
    ], (2600, 2600)))

    # 三、星形等值
    parts.append(heading("三、三绕组零序星形等值", 2))
    parts.append(math_line(msub("X", "H") + mr(" = ")
                           + mfrac(msub("U", "khm") + mr(" + ") + msub("U", "khl")
                                   + mr(" − ") + msub("U", "kml"), mr("2"))
                           + mr("·") + mfrac(msub("S", "B"), msub("S", "N")) + mr("/100/N")))
    parts.append(table([
        ("量", "标幺"),
        ("X_H", "%.6f" % si.x_h),
        ("X_M", "%.6f" % si.x_m),
        ("X_L", "%.6f" % si.x_l),
        ("X_T = X_H + X_M", "%.6f" % si.x_t),
    ], (2600, 2600)))

    # 四、节点电压（两侧）
    parts.append(heading("四、零序网节点电压", 2))
    parts.append(plain_line("短路点零序电压由 1.2 节单相接地算出，再用节点电压法求星点与另一侧母线："))
    rows = [("节点", "中压侧故障 U*", "高压侧故障 U*"),
            ("H（高压母线）", _cell(m_h0), _cell(h_h0)),
            ("N（星点）", _cell(m_n0), _cell(h_n0)),
            ("M（中压母线）", _cell(m_m0), _cell(h_m0))]
    parts.append(table(rows, (2600, 2200, 2200)))

    # 五、支路电流（两侧）
    parts.append(heading("五、零序网各支路电流", 2))
    parts.append(plain_line("各支路电流 = 端节点电压差 / 支路零序电抗（标幺）："))
    parts.append(table([
        ("支路", "中压侧故障", "高压侧故障"),
        ("I_HV0 = (U_N0−U_H0)/X_H", _cell(m_br.get("i_hv0")), _cell(h_br.get("i_hv0"))),
        ("I_MV0 = (U_M0−U_N0)/X_M", _cell(m_br.get("i_mv0")), _cell(h_br.get("i_mv0"))),
        ("I_L0  = U_N0/X_L", _cell(m_br.get("i_l0")), _cell(h_br.get("i_l0"))),
        ("I_sysH0 = U_H0/X0H", _cell(m_br.get("i_sys_h0")), _cell(h_br.get("i_sys_h0"))),
        ("I_sysM0 = U_M0/X0M", _cell(m_br.get("i_sys_m0")), _cell(h_br.get("i_sys_m0"))),
    ], (3200, 1900, 1900)))

    # 六、中性点电流（两侧）
    parts.append(heading("六、中性点电流与 I_z", 2))
    parts.append(plain_line("每侧中性点电流 = 该侧零序电流分量 × 3 × 该侧基准电流；"
                            "两侧方向相反，合成取有名值之差："))
    rows6 = [("故障侧", "I_n,HV (kA)", "I_n,MV (kA)", "I_z (kA)")]
    if has_m:
        rows6.append(("中压侧 M", "%.4f" % by_side["M"].i_n_hv,
                      "%.4f" % by_side["M"].i_n_mv, "%.4f" % by_side["M"].i_z))
    if has_h:
        rows6.append(("高压侧 H", "%.4f" % by_side["H"].i_n_hv,
                      "%.4f" % by_side["H"].i_n_mv, "%.4f" % by_side["H"].i_z))
    parts.append(table(rows6, (2200, 1900, 1900, 1900)))
    parts.append(math_line(msub("I", "n,HV") + mr(" = 3·") + msubsup("I", "HV0", "*")
                           + mr("·") + msub("I", "B,H")))
    parts.append(math_line(msub("I", "z") + mr(" = |") + msub("I", "n,HV") + mr(" − ")
                           + msub("I", "n,MV") + mr("|")))

    # 七、I_G（两侧）
    parts.append(heading("七、入地电流 I_G", 2))
    parts.append(math_line(msub("I", "g") + mr(" = max[(") + msub("I", "k1") + mr(" − ")
                           + msub("I", "z") + mr(")·") + msub("S", "f1") + mr(", ")
                           + msub("I", "z") + mr("·") + msub("S", "f2") + mr("]")))
    rows7 = [("故障侧", "I_k1 (kA)", "I_z (kA)", "I_G (kA)")]
    if has_m:
        rows7.append(("中压侧 M", "%.2f" % by_side["M"].ik1_ka,
                      "%.4f" % by_side["M"].i_z, "%.4f" % by_side["M"].ig_ground_ka))
    if has_h:
        rows7.append(("高压侧 H", "%.2f" % by_side["H"].ik1_ka,
                      "%.4f" % by_side["H"].i_z, "%.4f" % by_side["H"].ig_ground_ka))
    parts.append(table(rows7, (2200, 1900, 1900, 1900)))
    parts.append(para(run("结论：I_G = %.4f kA（%s侧故障）。"
                          % (best.ig_ground_ka,
                             "中压" if best.fault_side == "M" else "高压"),
                          size=10, bold=True)))

    # 插图形
    if images:
        parts.append(heading("八、附图", 2))
        for img in images:
            draw_picture(parts, img)

    # 九、说明
    parts.append(heading("九、说明", 2))
    parts.append(plain_line("1. 中间过程全部用标幺值，只在给出有名值结果时乘基准。"))
    parts.append(plain_line("2. 两侧中性点电压等级不同，I_z 必须用有名值相减，不能先标幺相减再换算。"))
    parts.append(plain_line("3. X_M 为负由 Uk 组合决定，属三绕组星形等值正常现象。"))
    parts.append(plain_line("4. 本计算只到 I_G；接地电阻、跨步/接触电压校核由后续模块完成。"))

    return write_docx("".join(parts), path)

