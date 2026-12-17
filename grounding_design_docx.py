# -*- coding: utf-8 -*-
"""接地设计计算书（GB/T 50065-2011）——纯标准库 OOXML + OMML，不依赖 python-docx。

输入是一份「快照」字典（grounding_design_page 的 _last）：
    ig / gt / L / W / rho / season / h / te / years
    allowed / secs / bar / layout / grid
    ion / ion_rate / ion_plan / vertical / n_rods / r1
    deep / deep_opts / physical / rho2_in / h2_in
    near / rnear / ins / rho_s / h_s / ts / final / ok
"""

from __future__ import annotations

from grounding_docx import (heading, para, plain_line, run, table, math_line,
                            write_docx, mr, msub, msup, mfrac)


def _span_summary(spans) -> str:
    cnt = {}
    for s in spans:
        k = round(float(s), 3)
        cnt[k] = cnt.get(k, 0) + 1
    return " + ".join("%g×%d" % (k, cnt[k]) for k in sorted(cnt))


def build_design_book(d: dict, path: str) -> str:
    ig = d["ig"]
    gt = d["gt"]
    L = d["L"]
    W = d["W"]
    rho = d["rho"]
    season = d["season"]
    h = d["h"]
    te = d["te"]
    years = d["years"]
    allowed = d["allowed"]
    secs = d["secs"]
    bar = d["bar"]
    lay = d["layout"]
    grid = d["grid"]
    ts = d["ts"]

    parts = []
    parts.append(heading("接地设计计算书", 1))
    parts.append(para(run("依据 GB/T 50065-2011《交流电气装置的接地设计规范》", 10)))

    # ------------------------------------------------------------------ 一
    parts.append(heading("一、输入参数", 2))
    measures = []
    if d.get("deep") is not None:
        measures.append("深井接地极（H=%g m，ρ₂=%g Ω·m）%s"
                        % (d["h2_in"], d["rho2_in"],
                           "＋物理降阻（井周 ρ 按 10 Ω·m）" if d.get("physical") else ""))
    if d.get("near") is not None:
        measures.append("与就近光伏地网相连（R邻=%g Ω，%d 根）"
                        % (d["rnear"], d["near"].conductors))
    if d.get("ion"):
        measures.append("离子接地极（单根降阻率 %.0f%%）" % (d["ion_rate"] * 100))
    if d.get("ins"):
        measures.append("加绝缘表层（ρ_s=%g Ω·m，h_s=%.2f m）"
                        % (d["rho_s"], d["h_s"] or 0.0))
    rows = [
        ("入地电流 I_G", "%.4f kA" % ig),
        ("接地方式", gt),
        ("变电站尺寸（长 × 宽）", "%g m × %g m" % (L, W)),
        ("土壤电阻率 ρ", "%g Ω·m" % rho),
        ("季节系数", "%.2f（ρ设计 = %.1f Ω·m）" % (season, rho * season)),
        ("接地网埋深 h", "%g m" % h),
        ("短路时间 t_e", "%g s" % te),
        ("设计年限", "%g a" % years),
        ("降阻措施", "；".join(measures) if measures else "无（仅方法一）"),
    ]
    parts.append(table(rows, (2600, 7000)))

    # ------------------------------------------------------------------ 二
    parts.append(heading("二、允许接地电阻（4.2.1）", 2))
    if gt == "有效接地":
        parts.append(math_line(mfrac(mr("2000"), msub("I", "G")) + mr(" = ")
                               + mr("%.6f Ω" % allowed), "（4.2.1-1）"))
        parts.append(plain_line("R ≤ 2000 / I_G = 2000 / %.1f = %.6f Ω"
                                % (ig * 1000.0, allowed)))
    else:
        parts.append(plain_line("非有效接地（过渡口径）：R ≤ 4 Ω —— 本算例允许 %.3f Ω" % allowed))
    if d.get("gpr_limit", 2000.0) >= 5000.0:
        parts.append(plain_line("按 4.2.1-1 第2款：符合 4.3.3 条时，接地网地电位升高可提高至 5 kV "
                                "→ 允许 R = 5000/I_G = %.6f Ω" % allowed))

    # ------------------------------------------------------------------ 三
    parts.append(heading("三、接地导体热稳定截面（附录 E.0.1）与腐蚀", 2))
    parts.append(math_line(msub("S", "g") + mr(" ≥ ") + mfrac(msub("I", "g"), mr("C"))
                           + mr("·√") + msub("t", "e"), "（C = 70，钢，初始 40℃ / 允许 400℃）"))
    parts.append(plain_line("接地引下线（全量）：S = ceil(%.2f × √%.2f) = %d mm²"
                            % (ig * 1000.0 / 70.0, te, secs.lead_mm2)))
    parts.append(plain_line("水平接地网（引下线的 75%%）：ceil(0.75 × %d) = %d mm²"
                            % (secs.lead_mm2, secs.grid_mm2)))
    parts.append(plain_line("腐蚀：热镀锌扁钢 0.065 mm/a（总厚度）× %g a = %.2f mm"
                            % (years, bar.loss_mm)))
    parts.append(plain_line("选型：%s（毛截面 %.0f mm²，扣腐后 %.1f mm² ≥ %d mm²）"
                            % (bar.label, bar.area_mm2, bar.net_area_mm2, secs.grid_mm2)))

    # ------------------------------------------------------------------ 四
    parts.append(heading("四、水平地网接地电阻（附录 A.0.3）", 2))
    parts.append(table([
        ("站房外廓（长 × 宽）", "%g × %g m" % (lay.station_length_m or lay.length_m,
                                             lay.station_width_m or lay.width_m)),
        ("每侧留边（长向 / 宽向）", "%g m / %g m（对称）" % (lay.margin_x_m, lay.margin_y_m)),
        ("接地网外缘（内净）", "%g × %g m" % (lay.length_m, lay.width_m)),
        ("接地网面积 S", "%.0f m²" % lay.area_m2),
        ("外缘边线总长 L₀", "%.0f m" % lay.perimeter_m),
        ("水平接地极总长 L", "%.0f m" % lay.total_length_m),
        ("跨数（长边 × 短边）", "%d × %d" % (lay.nx, lay.ny)),
        ("外缘四角倒圆半径", "R = %g m" % getattr(lay, "corner_radius_m", 0.0)),
        ("跨长（长边方向）", "%s m" % _span_summary(lay.spans_x or (lay.sx_m,) * lay.nx)),
        ("跨长（短边方向）", "%s m" % _span_summary(lay.spans_y or (lay.sy_m,) * lay.ny)),
        ("导体等效直径 d = b/2", "%.4f m（扁钢宽 %g mm）" % (grid.d_m, bar.width_mm)),
    ], (3600, 6000)))
    parts.append(plain_line("B = 1/(1 + 4.6·h/√S) = %.6f" % grid.B))
    parts.append(plain_line("α₁ = (3·ln(L₀/√S) − 0.2)·√S/L₀ = %.6f" % grid.alpha))
    parts.append(plain_line("R_e = 0.213·ρ/√S·(1+B) + ρ/(2πL)·(ln(S/(9hd)) − 5B) = %.6f Ω"
                            % grid.R_e))
    parts.append(plain_line("R_n = α₁·R_e = %.6f Ω（ρ 用设计值 %.1f Ω·m）"
                            % (grid.R_n, grid.rho_design)))

    # ------------------------------------------------------------------ 五
    if d.get("ion"):
        parts.append(heading("五、方法一：离子接地极（替换垂直接地极）", 2))
        plan = d["ion_plan"]
        parts.append(plain_line("单根降阻率 %.0f%% → R_ion = R_normal × (1 − %.2f)"
                                % (plan.reduction * 100, plan.reduction)))
        parts.append(plain_line("垂直接地极总数 %d 根；R_normal = %.4f Ω → R_ion = %.4f Ω"
                                % (plan.total, plan.R_normal, plan.R_ion)))
        parts.append(plain_line("逐根替换：换到第 %d 根时 R_total = %.6f Ω（%s）；"
                                "若全换完仍不够就全换完。"
                                % (plan.replaced, plan.R_total,
                                   "合格" if plan.passed else "不合格")))
    else:
        parts.append(heading("五、方法一：垂直接地极（附录 A.0.1 + 5.1.9）", 2))
        v = d["vertical"]
        parts.append(plain_line("交点 %d 个 × 85%% 填充 = %d 根；l=%.0f m；d=%.1f mm"
                                % (int(round(v.nodes * v.fill)), v.count,
                                   v.length_m, v.diameter_mm)))
        parts.append(math_line(msub("R", "v") + mr(" = ") + mfrac(mr("ρ"), mr("2πl"))
                               + mr("·(ln") + mfrac(mr("8l"), mr("d")) + mr(" − 1)"),
                               "（A.0.1）= %.4f Ω" % v.R_rod))
        parts.append(plain_line("R_v/n = %.6f Ω；η = %.2f（表 F.0.4，>6 根取 0.65）"
                                % (v.R_vertical, v.eta)))
        parts.append(plain_line("R = [(R_v/n)·R_n] / [(R_v/n)+R_n] × 1/η = %.6f Ω"
                                % v.R_total))

    # ------------------------------------------------------------------ 六
    if d.get("deep") is not None:
        deep = d["deep"]
        parts.append(heading("六、方法二：深井接地极（附录 A.0.5）", 2))
        parts.append(plain_line("井深 l = min(40, (短边−8)/2) 按 5 m 取整 = %.0f m；d = %.2f m"
                                % (deep.depth_m, deep.diameter_m)))
        parts.append(plain_line("ρa = %.4f Ω·m；C = %.6f；单井 R_well = %.4f Ω"
                                % (deep.rho_a, deep.C, deep.R_well)))
        if d.get("physical"):
            parts.append(plain_line("物理降阻：井的土壤电阻率整个按 10 Ω·m 计"
                                    "（ρa=%.2f，C=%.2f）" % (deep.rho_a, deep.C)))
        parts.append(plain_line("井位（四角优先 + 最远点贪心，井距 ≥ 2×井深）："))
        for i, (x, y) in enumerate(deep.positions, 1):
            parts.append(plain_line("  井%d：(%.0f, %.0f) m" % (i, x, y)))
        opts = d.get("deep_opts") or ()
        if opts:
            rows = [("井数 n", "η", "R_total (Ω)")]
            for s in opts:
                rows.append((str(s.count), "%.2f" % s.eta, "%.6f" % s.R_total))
            parts.append(table(rows, (2400, 2400, 4800)))
        tgt = d.get("target", 0.0) or 0.0
        if tgt > 0:
            parts.append(plain_line("井数：打够就停——从 n=1 起逐口加井，第一个 R_total ≤ 目标 %.6f Ω "
                                    "的 n = %d → %.6f Ω%s"
                                    % (tgt, deep.count, deep.R_total,
                                       "" if deep.R_total <= tgt else "（全打完仍不够）")))
        else:
            parts.append(plain_line("井数：打够就停——n = %d → %.6f Ω"
                                    % (deep.count, deep.R_total)))

    # ------------------------------------------------------------------ 七
    if d.get("near") is not None:
        near = d["near"]
        parts.append(heading("七、方法三：与就近光伏地网相连（直接并联）", 2))
        parts.append(plain_line("R = R_main·R_near/(R_main + R_near) = %.6f·%.2f/(%.6f+%.2f)"
                                " = %.6f Ω" % (near.R_main, near.R_near, near.R_main,
                                               near.R_near, near.R_total)))
        parts.append(plain_line("接出 %d 根；不计遮蔽系数、不计连接线电阻。"
                                % near.conductors))

    # ------------------------------------------------------------------ 八
    parts.append(heading("八、接触电位差与跨步电位差（4.2.2 + 附录 D + 附录 C）", 2))
    if gt == "有效接地":
        parts.append(math_line(msub("U", "t") + mr(" = ")
                               + mfrac(mr("174 + 0.17·ρ_s·C_s"), mr("√t_s")),
                               "（4.2.2-1）= %.2f V" % ts.U_t_allow))
        parts.append(math_line(msub("U", "s") + mr(" = ")
                               + mfrac(mr("174 + 0.7·ρ_s·C_s"), mr("√t_s")),
                               "（4.2.2-2）= %.2f V" % ts.U_s_allow))
    else:
        parts.append(plain_line("非有效接地 4.2.2-3/-4：U_t = 50 + 0.05ρ_sC_s = %.2f V；"
                                "U_s = 50 + 0.2ρ_sC_s = %.2f V"
                                % (ts.U_t_allow, ts.U_s_allow)))
    parts.append(plain_line("表层参数：ρ_s = %g Ω·m；%s"
                            % (ts.rho_s,
                               ("h_s = %.2f m → C_s = %.6f（附录 C 镜像级数）"
                                % (ts.h_s, ts.cs)) if ts.h_s else
                               "C_s = %.2f（未加表层）" % ts.cs)))
    parts.append(plain_line("n = %.4f；K_h = %.4f；K_m = %.4f；K_i = 0.644 + 0.148n = %.4f"
                            % (ts.n, ts.K_h, ts.K_m, ts.K_i)))
    parts.append(plain_line("L_M = %.1f m；L_s = %.1f m；K_s = %.4f"
                            % (ts.L_M, ts.L_s, ts.K_s)))
    deep = d.get("deep")
    if deep is not None:
        parts.append(plain_line("深井 %d 口 × %.0f m = %.0f m，也按垂直接地极计入 L_M、L_s"
                                "（单根 %.0f m 单独套系数）"
                                % (deep.count, deep.depth_m,
                                   deep.count * deep.depth_m, deep.depth_m)))
    parts.append(plain_line("接触：U_m = %.2f V ＞/≤ 允许 %.2f V → %.3f×（%s）"
                            % (ts.U_m, ts.U_t_allow, ts.touch_ratio,
                               "合格" if ts.touch_passed else "不合格")))
    parts.append(plain_line("跨步：U_s = %.2f V ＞/≤ 允许 %.2f V → %.3f×（%s）"
                            % (ts.U_s, ts.U_s_allow, ts.step_ratio,
                               "合格" if ts.step_passed else "不合格")))
    if d.get("local"):
        parts.append(plain_line("局部加密粗估（0.8 m 高、1 m 方格、四周和底部与原网连通）："
                                "只把 K_m 换成 D=1 m、h=0.8 m（同扁钢 d=%.4f m）→ K_m=%.4f，"
                                "K_i、L_M 仍用全局 → U_m≈%.1f V（允许 %.2f V，%.2f×）"
                                % (d["bar"].width_mm / 2000.0, d["local_km"], ts.K_i,
                                   d["local_um"], ts.U_t_allow,
                                   d["local_um"] / ts.U_t_allow)))
        parts.append(plain_line("注：局部加密是粗估（非规范算法）——只把 K_m 换成局部 D、h，"
                                "K_i 和 L_M 未动。"))

    # ------------------------------------------------------------------ 九
    parts.append(heading("九、地电位升高与低压反击（4.3.3）", 2))
    if d.get("gt", "有效接地") == "有效接地":
        parts.append(plain_line("地电位升高 U_GPR = I_G·R = %.1f V（限值 %g V）"
                                % (d.get("gpr_v", 0.0), d.get("gpr_limit", 2000.0))))
        if d.get("target", allowed) < allowed - 1e-12:
            parts.append(plain_line("低压反击约束：R 还要继续降到 ≤ %.6f Ω（GPR ≤ 耐受/1.4 = %.0f V）"
                                    % (d.get("target"), d.get("withstand_v", 0.0) / 1.4)))
        if d.get("lv_needed"):
            lv = d.get("lv")
            parts.append(plain_line("0.4 kV 绕组短时(1min)交流耐受电压 = %.0f V；应 ≥ 1.4×U_GPR = %.0f V"
                                    " → %s（%.2f×）"
                                    % (d.get("withstand_v", 0.0), lv.required_v,
                                       "合格" if lv.passed else "不合格", lv.ratio)))
        else:
            parts.append(plain_line("U_GPR ≤ 2000 V，不触发 4.3.3 条。"))
        parts.append(plain_line("注：U_GPR＞2000 V 时还应满足 4.3.3 的 TN 系统、二次电缆屏蔽、"
                                "避雷器吸能、隔离措施等，且接触/跨步须合格。"))
    else:
        parts.append(plain_line("地电位升高 U_GPR = I_G·R = %.1f V（非有效接地，"
                                "不适用 4.3.3 的低压反击校核）" % d.get("gpr_v", 0.0)))

    # ------------------------------------------------------------------ 十
    parts.append(heading("十、结论", 2))
    parts.append(plain_line("最终接地电阻 R = %.6f Ω；允许 %.6f Ω → %s"
                            % (d["final"], allowed,
                               "合格" if d["ok"] else "不合格（%.3f× 允许值）"
                               % (d["final"] / allowed))))
    parts.append(plain_line("接触电位差：%s；跨步电位差：%s"
                            % ("合格" if ts.touch_passed else "不合格",
                               "合格" if ts.step_passed else "不合格")))
    all_ok = bool(d.get("ok")) and ts.touch_passed and ts.step_passed
    parts.append(plain_line("综合结论：%s"
                            % ("合格" if all_ok else "不合格（见上文不合格项）")))
    if d.get("ins"):
        parts.append(plain_line("已按高阻绝缘表层复核（ρ_s=%g Ω·m，h_s=%.2f m，C_s=%.4f）。"
                                % (ts.rho_s, ts.h_s or 0.0, ts.cs)))

    return write_docx("".join(parts), path)
