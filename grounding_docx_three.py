# -*- coding: utf-8 -*-
"""三电压等级（三绕组）计算书生成：4→4 反推、零序网、中性点电流、I_G。"""
from __future__ import annotations

from typing import List, Sequence

from grounding_docx import (  # noqa: F401
    heading, para, plain_line, run, table, math_line, write_docx,
    mr, msub, msup, msubsup, mfrac, mdelim,
)


def _fmt(v, dec=4, unit=""):
    if v is None:
        return "∞"
    return ("%.*f%s" % (dec, v, unit))


def build_calcbook_three(si, infl, params: dict, path: str) -> str:
    """si: SystemImpedance；infl: ThreeInflow；params: 输入参数 dict。"""
    u_h = params["u_h"]
    u_m = params["u_m"]
    u_l = params.get("u_l")
    mode = params.get("mode", "有源")
    sf1 = params.get("sf1", 0.5)
    sf2 = params.get("sf2", 0.9)
    ib_h = params.get("ib_h")
    ib_m = params.get("ib_m")
    ib_l = params.get("ib_l")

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

    # 二、系统阻抗反推
    parts.append(heading("二、系统阻抗反推", 2))
    parts.append(plain_line("由两侧三相、单相短路电流反推两侧系统正序、零序标幺电抗："))
    parts.append(table([
        ("量", "标幺"),
        ("X1H", _fmt(si.x1_h, 6)),
        ("X0H", _fmt(si.x0_h, 6)),
        ("X1M", _fmt(None if si.x1_m > 1e8 else si.x1_m, 6)),
        ("X0M", _fmt(None if si.x0_m > 1e8 else si.x0_m, 6)),
    ], (2600, 2600)))

    # 三、星形等值
    parts.append(heading("三、三绕组零序星形等值", 2))
    parts.append(math_line(mfrac(run("X_H", size=10) and msub("X", "H"), mr("1"))
                           if False else msub("X", "H") + mr(" = ")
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

    # 四、零序网节点电压
    parts.append(heading("四、零序网节点电压", 2))
    parts.append(plain_line("以短路点零序电压 U_M0*（由 1.2 节单相接地算出）为起点，用节点电压法求星点与高压母线："))
    inner = si.x_l and 1.0 / (1.0 / si.x_l + 1.0 / (si.x_h + si.x0_h))
    u_m0 = params.get("u_m0_pu")
    u_n0 = params.get("u_n0_pu")
    u_h0 = params.get("u_h0_pu")
    parts.append(math_line(msubsup("U", "N0", "*") + mr(" = ") + msubsup("U", "M0", "*")
                           + mr(" · ")
                           + mfrac(msub("X", "L") + mr("∥(") + msub("X", "H") + mr("+")
                                   + msub("X", "H0") + mr(")"),
                                   msub("X", "M") + mr(" + ")
                                   + msub("X", "L") + mr("∥(") + msub("X", "H") + mr("+")
                                   + msub("X", "H0") + mr(")"))))
    parts.append(table([
        ("节点", "标幺电压"),
        ("U_M0*（中压母线）", _fmt(u_m0, 6)),
        ("U_N0*（星点）", _fmt(u_n0, 6)),
        ("U_H0*（高压母线）", _fmt(u_h0, 6)),
    ], (3000, 2600)))

    # 五、零序支路电流
    parts.append(heading("五、零序网各支路电流", 2))
    parts.append(table([
        ("支路", "标幺", "运行方向"),
        ("I_HV0 = (U_N0−U_H0)/X_H", "%+.6f" % (params.get("i_hv0_pu") or 0.0), "H→N"),
        ("I_MV0 = (U_M0−U_N0)/X_M", "%+.6f" % (params.get("i_mv0_pu") or 0.0), "N→M"),
        ("I_L0  = U_N0/X_L", "%+.6f" % (params.get("i_l0_pu") or 0.0), "地→N"),
        ("I_sysH0 = U_H0/X0H", "%+.6f" % (params.get("i_sys_h0_pu") or 0.0), "H→地"),
        ("I_sysM0 = U_M0/X0M", "%+.6f" % (params.get("i_sys_m0_pu") or 0.0), "M→地"),
    ], (3400, 1800, 1800)))

    # 六、中性点电流
    parts.append(heading("六、中性点电流与 I_z", 2))
    parts.append(plain_line("每侧绕组中性点电流 = 该侧零序电流分量 × 3，再乘该侧基准电流换成有名值："))
    parts.append(math_line(msub("I", "n,HV") + mr(" = 3·") + msubsup("I", "HV0", "*")
                           + mr("·") + msub("I", "B,H")
                           + mr(" = 3×%.6f×%.4f = %.4f kA"
                                % (params.get("i_hv0_pu") or 0.0, ib_h or 0.0,
                                   infl.i_n_hv))))
    parts.append(math_line(msub("I", "n,MV") + mr(" = 3·") + msubsup("I", "MV0", "*")
                           + mr("·") + msub("I", "B,M")
                           + mr(" = 3×%.6f×%.4f = %.4f kA"
                                % (params.get("i_mv0_pu") or 0.0, ib_m or 0.0,
                                   infl.i_n_mv))))
    parts.append(plain_line("两侧中性点电流方向相反（一侧流入星点、另一侧流出），"
                            "故取两者有名值之差："))
    parts.append(math_line(msub("I", "z") + mr(" = |") + msub("I", "n,HV") + mr(" − ")
                           + msub("I", "n,MV") + mr("| = |%.4f − %.4f| = %.4f kA"
                                                    % (infl.i_n_hv, infl.i_n_mv, infl.i_z))))

    # 七、I_G
    parts.append(heading("七、入地电流 I_G", 2))
    parts.append(math_line(msub("I", "g") + mr(" = max[(") + msub("I", "k1") + mr(" − ")
                           + msub("I", "z") + mr(")·") + msub("S", "f1") + mr(", ")
                           + msub("I", "z") + mr("·") + msub("S", "f2") + mr("]")))
    parts.append(math_line(msub("I", "G") + mr(" = ") + msub("D", "f") + mr("·")
                           + msub("I", "g") + mr(" = %.4f kA" % infl.ig_ground_ka)))

    # 八、说明
    parts.append(heading("八、说明", 2))
    parts.append(plain_line("1. 中间过程全部用标幺值，只在给出有名值结果时乘基准。"))
    parts.append(plain_line("2. 两侧中性点电压等级不同，I_z 必须用有名值相减，不能先标幺相减再换算。"))
    parts.append(plain_line("3. X_M 为负由 Uk 组合决定，属三绕组星形等值正常现象。"))
    parts.append(plain_line("4. 本计算只到 I_G；接地电阻、跨步/接触电压校核由后续模块完成。"))

    return write_docx("".join(parts), path)


