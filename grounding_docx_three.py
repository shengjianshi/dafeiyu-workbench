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
    parts.append(heading("入地电流计算书（三电压等级）：I_G", 1))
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


def build_calcbook_pns(pos, zero, best, params: dict, path: str,
                       images: Optional[List[str]] = None) -> str:
    """新三绕组模型计算书：正序反推 X1/X2/X3 + 零序 X5 步进解 X4/X6 + I_G。

    pos/zero/best: solve_positive_auto / solve_zero_network 的返回。
    """
    u_h, u_m, u_l = params["u_h"], params["u_m"], params["u_l"]
    sf1 = params.get("sf1", 0.5)
    sf2 = params.get("sf2", 0.9)
    branches = params.get("branches") or []

    parts: List[str] = []
    parts.append(heading("入地电流计算书（三电压等级·新模型）：I_G", 1))
    parts.append(para(run("依据对称分量法 + 多台三绕组正/零序节点导纳网络；"
                          "标幺基准 S_B = 100 MVA、U_B = 主分接电压（Uk 直接按 S_B/S_N 折算）",
                          size=9), align="center"))

    # 一、输入
    parts.append(heading("一、输入参数", 2))
    parts.append(table([
        ("参数", "数值"),
        ("电压等级组合", "%g / %g / %g kV" % (u_h, u_m, u_l)),
        ("高压侧 I_k3,H / I_k1,H", "%.3f / %.3f kA" % (params["ik3h"], params["ik1h"])),
        ("中压侧 I_k3,M / I_k1,M", "%.3f / %.3f kA" % (params["ik3m"], params["ik1m"])),
        ("低压侧 I_k3,L", "%.3f kA" % params["ik3l"]),
        ("变压器台数 × 容量", "%d × %g MVA" % (params["count"], params["capacity"])),
        ("Uk 高-中 / 高-低 / 中-低", "%.1f / %.1f / %.1f %%" % (
            params["uk_hm"], params["uk_hl"], params["uk_ml"])),
        ("主分接电压（高/中/低）", "%.1f / %.1f / %.1f kV" % (
            params.get("tap_h", u_h), params.get("tap_m", u_m), params.get("tap_l", u_l))),
        ("分流系数 S_f1 / S_f2", "%.2f / %.2f" % (sf1, sf2)),
    ], (4200, 3800)))

    # 二、基准与变压器星形等值
    parts.append(heading("二、基准与变压器星形等值", 2))
    parts.append(plain_line("I_B = S_B / (√3·U_B)，U_B 取主分接电压："))
    parts.append(table([
        ("侧", "U_B (kV)", "I_B (kA)"),
        ("高压 H", "%.1f" % params.get("tap_h", u_h), "%.4f" % params["ib_h"]),
        ("中压 M", "%.1f" % params.get("tap_m", u_m), "%.4f" % params["ib_m"]),
        ("低压 L", "%.1f" % params.get("tap_l", u_l), "%.4f" % params["ib_l"]),
    ], (2200, 2200, 2200)))
    parts.append(math_line(msub("X", "H") + mr(" = ")
                           + mfrac(msub("U", "khm") + mr(" + ") + msub("U", "khl")
                                   + mr(" − ") + msub("U", "kml"), mr("2"))
                           + mr("·") + mfrac(msub("S", "B"), msub("S", "N"))
                           + mr(" / 100 / N")))
    parts.append(plain_line("同理 X_M、X_L；单台标幺（3 台各自一条星形支路，低压侧彼此不连）："))
    rows2 = [("台号", "X_H", "X_M", "X_L")]
    for i, (x_h, x_m, x_l) in enumerate(branches, 1):
        rows2.append(("第 %d 台" % i, "%.6f" % x_h, "%.6f" % x_m, "%.6f" % x_l))
    parts.append(table(rows2, (1800, 2200, 2200, 2200)))

    # 三、正序反推
    parts.append(heading("三、正序网络反推 X1 / X2 / X3", 2))
    parts.append(plain_line("节点 [H, M, N1…Nn]（X_L 端 L 浮空不参与）；"
                            "节点导纳矩阵 + 三侧三相短路方程，最小二乘（高斯-牛顿）反推："))
    parts.append(plain_line("Y_HH = 1/X1 + 1/X2 + Σ 1/X_H,i ；"
                            "Y_MM = 1/X3 + 1/X2 + Σ 1/X_M,i ；"
                            "Y_HM = −1/X2 ； 其余为 X_H/X_M 支路。"))
    parts.append(table([
        ("量", "标幺"),
        ("X1（高压系统正序）", "%.6f" % pos["x1"]),
        ("X2（高–中联络正序）", "%.6f" % pos["x2"]),
        ("X3（中压系统正序）",
         "∞（中压无源，按高+低压方程反推 X1/X2）" if pos.get("mode") == "无源"
         else "%.6f" % pos["x3"]),
        ("正序模式", pos.get("mode", "有源")),
    ], (3200, 3600)))
    parts.append(plain_line("三相短路：在故障节点 f 令 U_f = 0，删 f 行/列解其余节点电压，"
                            "I_f = J_f − Σ Y_fj·U_j；反推目标为三侧三相电流与给定值一致。"))

    # 四、零序网络
    parts.append(heading("四、零序网络（X5 步进）", 2))
    parts.append(plain_line("零序网：X4（H 系统零序到地）、X6（M 系统零序到地）、"
                            "X5（高–中联络零序）、各台 X_H/X_M/X_L 星形（d 接，N_i 经 X_L 入地）。"))
    parts.append(math_line(msub("Y", "HH") + mr(" = 1/") + msub("X", "4") + mr(" + 1/")
                           + msub("X", "5") + mr(" + Σ 1/") + msub("X", "H,i")
                           + mr(" ;  ") + msub("Y", "MM") + mr(" = 1/") + msub("X", "6")
                           + mr(" + 1/") + msub("X", "5") + mr(" + Σ 1/") + msub("X", "M,i")))
    parts.append(plain_line("单相接地：I_k1* = 3 / (2·Z1_ff + Z0_ff)，"
                            "Z1_ff、Z0_ff 为去源正序/零序节点阻抗矩阵对角元。"))
    parts.append(plain_line("X5 按对数步进（1e-4 … 1e4 + 1e9 断开档）；"
                            "每档用高、中压单相电流解 X4/X6（两个方程），再算两侧 I_G 取大；"
                            "最后取所有可解档的 I_G 最大值。"))

    rows4 = [("X5", "X4", "X6", "I_G (kA)", "故障侧")]
    ok_rows = [r for r in zero.get("x5_rows", []) if r.get("ok")]
    if len(ok_rows) > 15:
        picked = []
        for r in ok_rows[:8] + [best] + ok_rows[-4:]:
            if r not in picked:
                picked.append(r)
        parts.append(plain_line("（X5 档位较多，下表为节选：前 8 档 + 最优点 + 末 4 档；"
                                "共 %d 个可解档）" % len(ok_rows)))
        show_rows = picked
    else:
        show_rows = ok_rows
    for r in show_rows:
        rows4.append(("%g" % r["x5"], "%.6f" % r["x4"], "%.6f" % r["x6"],
                      "%.4f" % r["ig"], "H" if r.get("side") == "H" else "M"))
    parts.append(table(rows4, (1700, 1700, 1700, 1700, 1200)))
    parts.append(plain_line("可解档 %d 个；I_G 最大档：X5 = %.6g，X4 = %.6f，X6 = %.6f。"
                            % (len(ok_rows), best["x5"], best["x4"], best["x6"])))

    # 五、最佳档结果
    parts.append(heading("五、入地电流 I_G（最佳档）", 2))
    parts.append(math_line(msub("I", "n,HV") + mr(" = 3·|") + msubsup("I", "HV0", "*")
                           + mr("|·") + msub("I", "B,H") + mr(" ;  ")
                           + msub("I", "z") + mr(" = |") + msub("I", "n,HV")
                           + mr(" − ") + msub("I", "n,MV") + mr("|")))
    parts.append(math_line(msub("I", "g") + mr(" = max[(") + msub("I", "k1") + mr(" − ")
                           + msub("I", "z") + mr(")·") + msub("S", "f1") + mr(", ")
                           + msub("I", "z") + mr("·") + msub("S", "f2") + mr("]")))
    parts.append(table([
        ("量", "数值"),
        ("故障侧", "高压 H" if best.get("side") == "H" else "中压 M"),
        ("I_n,HV (kA)", "%.4f" % best["i_n_hv"]),
        ("I_n,MV (kA)", "%.4f" % best["i_n_mv"]),
        ("I_z (kA)", "%.4f" % best["i_z"]),
        ("I_k1 (kA)", "%.3f" % best["ik1"]),
        ("I_G (kA)", "%.4f" % best["ig"]),
        ("拟合残差", "%.2e" % best.get("rel", 0.0)),
    ], (3200, 3600)))
    parts.append(para(run("结论：I_G = %.3f kA（%s侧故障，X5 步进取最大）。"
                          % (best["ig"], "高压" if best.get("side") == "H" else "中压"),
                          size=10, bold=True)))

    # 六、附图
    if images:
        parts.append(heading("六、附图（正序 / 零序等效）", 2))
        for img in images:
            draw_picture(parts, img)

    # 七、说明
    parts.append(heading("七、说明", 2))
    parts.append(plain_line("1. 中间过程全部用标幺值，只在给出有名值结果时乘基准。"))
    parts.append(plain_line("2. 由 Uk 直接按 S_B/S_N 折算，不做 (U_N/U_B)² 电压折算。"))
    parts.append(plain_line("3. 零序只知高、中压单相电流，未知 X4/X5/X6 共 3 个、方程 2 个；"
                            "按 X5 步进求解 X4/X6，取 I_G 最大档（偏安全）。"))
    parts.append(plain_line("4. X_M 为负由 Uk 组合决定，属三绕组星形等值正常现象。"))
    parts.append(plain_line("5. 本计算只到 I_G；接地电阻、跨步/接触电压校核由接地设计模块完成。"))

    return write_docx("".join(parts), path)
