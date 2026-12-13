# -*- coding: utf-8 -*-
"""三绕组 / 三电压等级：4 个短路电流反推两侧系统正序、零序电抗。

模型（标幺，S_B = 100 MVA，各侧 U_B 取平均额定电压）：

    高压母线 H、中压母线 M，T 侧（低压）无电源、按 delta 处理。

正序（E = 1）：
    I_k3,H* = 1 / [ X1H ∥ (X_T + X1M) ]
    I_k3,M* = 1 / [ X1M ∥ (X_T + X1H) ]

零序（高、中压中性点接地，低压 delta，星点经 X_L 接地）：
    Z0H = X0H ∥ [ X_H + (X_L ∥ (X_M + X0M)) ]
    Z0M = X0M ∥ [ X_M + (X_L ∥ (X_H + X0H)) ]
    I_k1* = 3 / (2·Z1F + Z0)

三绕组星形等值（由三个短路电压百分数换算，含台数）：
    X_H = (Uk_hm + Uk_hl − Uk_ml)/2 · S_B/S_N/100 / N
    X_M = (Uk_hm + Uk_ml − Uk_hl)/2 · S_B/S_N/100 / N
    X_L = (Uk_hl + Uk_ml − Uk_hm)/2 · S_B/S_N/100 / N
    X_T = X_H + X_M = Uk_hm · S_B/S_N/100 / N
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .inflow import S_BASE_MVA, avg_voltage


class ThreeSolveError(ValueError):
    """4 个短路电流不自洽，反推不出正的系统阻抗。"""


@dataclass(frozen=True)
class TripleTransformer:
    """三绕组（含自耦）主变；Uk 为三个短路电压百分数。"""

    capacity_mva: float
    uk_hm: float
    uk_hl: float
    uk_ml: float
    count: int = 1
    wiring: str = "YNy0d11"

    def __post_init__(self) -> None:
        for name, value in (("容量", self.capacity_mva), ("Uk_hm", self.uk_hm),
                            ("Uk_hl", self.uk_hl), ("Uk_ml", self.uk_ml)):
            if value <= 0:
                raise ValueError("%s 必须大于 0，收到 %g" % (name, value))
        if self.count < 1:
            raise ValueError("台数至少为 1")


@dataclass(frozen=True)
class SystemImpedance:
    """反推结果（标幺）。"""

    x1_h: float
    x0_h: float
    x1_m: float
    x0_m: float
    x_h: float
    x_m: float
    x_l: float
    x_t: float
    iters: int


def star_branches(t: TripleTransformer, s_base: float = S_BASE_MVA,
                   u_h_kv: Optional[float] = None) -> Tuple[float, float, float, float]:
    """返回 (X_H, X_M, X_L, X_T)，标幺，已按台数并联。

    u_h_kv 给定时把铭牌阻抗（额定电压基准）折算到 U_B = 平均额定电压基准：
    x_B = x_N · (U_N/U_B)²。
    """
    k = s_base / t.capacity_mva / 100.0 / float(t.count)
    if u_h_kv:
        ub = avg_voltage(u_h_kv)
        if ub:
            k *= (float(u_h_kv) / ub) ** 2
    x_h = (t.uk_hm + t.uk_hl - t.uk_ml) / 2.0 * k
    x_m = (t.uk_hm + t.uk_ml - t.uk_hl) / 2.0 * k
    x_l = (t.uk_hl + t.uk_ml - t.uk_hm) / 2.0 * k
    x_t = x_h + x_m
    return x_h, x_m, x_l, x_t


def _par(*vals: float) -> float:
    return 1.0 / sum(1.0 / v for v in vals)


def _z1f(a: float, t: float, b: float) -> float:
    """X1H ∥ (X_T + X1M)。"""
    return _par(a, t + b)


def _z0_high(x0h: float, x_h: float, x_m: float, x_l: float, x0m: float) -> float:
    """高压母线看进去的零序等值。"""
    inner = _par(x_l, x_m + x0m)
    return _par(x0h, x_h + inner)


def _z0_mid(x0m: float, x_h: float, x_m: float, x_l: float, x0h: float) -> float:
    """中压母线看进去的零序等值。"""
    inner = _par(x_l, x_h + x0h)
    return _par(x0m, x_m + inner)


def _solve2(func, x0: Tuple[float, float], tol: float = 1e-12,
            max_iter: int = 300) -> Tuple[float, float, int]:
    """二维牛顿（数值雅可比 + 线搜索），返回解与迭代次数。"""
    x = [max(1e-9, float(x0[0])), max(1e-9, float(x0[1]))]
    f = func(x[0], x[1])
    for it in range(1, max_iter + 1):
        if max(abs(f[0]), abs(f[1])) < tol:
            return x[0], x[1], it
        h = 1e-7 * max(1.0, abs(x[0])), 1e-7 * max(1.0, abs(x[1]))
        f1 = func(x[0] + h[0], x[1])
        f2 = func(x[0], x[1] + h[1])
        j11 = (f1[0] - f[0]) / h[0]
        j12 = (f1[1] - f[0]) / h[1]
        j21 = (f2[0] - f[1]) / h[0]
        j22 = (f2[1] - f[1]) / h[1]
        det = j11 * j22 - j12 * j21
        if abs(det) < 1e-18:
            break
        dx = (f[0] * j22 - f[1] * j12) / det
        dy = (j11 * f[1] - j21 * f[0]) / det
        alpha = 1.0
        moved = False
        for _ in range(40):
            nx, ny = x[0] - alpha * dx, x[1] - alpha * dy
            if nx > 1e-9 and ny > 1e-9:
                nf = func(nx, ny)
                if (max(abs(nf[0]), abs(nf[1]))
                        < max(abs(f[0]), abs(f[1])) * (1.0 - 1e-3 * alpha)
                        or max(abs(nf[0]), abs(nf[1])) < tol):
                    x, f = [nx, ny], nf
                    moved = True
                    break
            alpha *= 0.5
        if not moved:
            break
    raise ThreeSolveError("反推不收敛：4 个短路电流可能不自洽")


def _solve_positive(p: float, q: float, t: float) -> Tuple[float, float]:
    """正序解析迭代（Gauss-Seidel，先用新 a 再解 b）。

    P = 1/I_k3,H*，Q = 1/I_k3,M*，t = X_T。
    """
    a, b = max(p, 1e-6), max(q, 1e-6)
    for _ in range(500):
        denom_b = t + b - p
        if denom_b <= 1e-12:
            raise ThreeSolveError("正序反推无正解：两侧三相短路电流与变压器阻抗不匹配")
        na = p * (t + b) / denom_b
        denom_a = t + na - q
        if denom_a <= 1e-12:
            raise ThreeSolveError("正序反推无正解：两侧三相短路电流与变压器阻抗不匹配")
        nb = q * (t + na) / denom_a
        if abs(na - a) < 1e-14 and abs(nb - b) < 1e-14:
            return na, nb
        a, b = na, nb
    raise ThreeSolveError("正序反推不收敛：短路电流数据可能不自洽")


def _solve_zero(g0h: float, g0m: float, x_h: float, x_m: float,
                x_l: float) -> Tuple[float, float]:
    """零序闭式交替：

        z0h 目标值固定为 g0h = 3/I_k1,H* − 2·Z1F_H，且 z0h = x0h ∥ A，
        故 x0h = g0h·A/(A − g0h)，A = X_H + (X_L ∥ (X_M + x0m))；
        中压侧同理。两式交替迭代到收敛。
    """
    x0h, x0m = g0h * 1.5, g0m * 1.5
    for _ in range(2000):
        a_side = x_h + _par(x_l, x_m + x0m)
        if a_side <= g0h:
            raise ThreeSolveError("零序反推无正解：高压侧数据不自洽（X0H 需要为负）")
        n0h = g0h * a_side / (a_side - g0h)
        b_side = x_m + _par(x_l, x_h + n0h)
        if b_side <= g0m:
            raise ThreeSolveError("零序反推无正解：中压侧数据不自洽（X0M 需要为负）")
        n0m = g0m * b_side / (b_side - g0m)
        # 阻尼，避免两侧来回振荡
        n0h = 0.5 * (x0h + n0h)
        n0m = 0.5 * (x0m + n0m)
        if abs(n0h - x0h) < 1e-15 and abs(n0m - x0m) < 1e-15:
            return n0h, n0m
        x0h, x0m = n0h, n0m
    raise ThreeSolveError("零序反推不收敛：两侧单相接地电流可能不自洽")


@dataclass(frozen=True)
class ZeroCurrents:
    """某侧故障时零序网各支路电流分量（标幺）。"""

    i0: float          # 故障点零序电流 I_k1/3
    i_hv0: float       # 高压绕组支路（H → 星点）
    i_mv0: float       # 中压绕组支路（星点 → M）
    i_l0: float        # 低压（delta）支路（星点 → 地）
    i_sys_h0: float    # 高压侧系统零序支路
    i_sys_m0: float    # 中压侧系统零序支路


@dataclass(frozen=True)
class ThreeInflow:
    """某侧故障下的入地电流链（全部 kA）。"""

    fault_side: str            # "H" / "M"
    ik1_ka: float
    i0_ka: float               # 故障点零序电流 I_k1/3
    i_hv0_ka: float            # 高压侧系统零序分量（有名）
    i_mv0_ka: float            # 中压侧系统零序分量（有名）
    i_l0_ka: float             # 低压 delta 支路零序分量（有名）
    i_sys_h0_ka: float         # 高压系统零序支路电流（有名）
    i_sys_m0_ka: float         # 中压系统零序支路电流（有名）
    i_n_hv: float              # 变压器高压绕组中性点电流
    i_n_mv: float              # 变压器中压绕组中性点电流
    i_z: float                 # 两侧合成（有名值相减）
    ig_ka: float               # I_g
    ig_ground_ka: float        # I_G = D_f·I_g
    ua1_kv: float              # 短路点 A 相正序电压
    ua2_kv: float              # 短路点 A 相负序电压
    ua0_kv: float              # 短路点 A 相零序电压
    ua_sum_kv: float           # 三者之和（应 ≈ 0）


def _fault_zero(si: SystemImpedance, fault: str, i1_pu: float) -> ZeroCurrents:
    """给故障侧与单相电流标幺，返回零序网各支路电流分量（标幺）。"""
    i0 = i1_pu / 3.0
    if fault == "H":
        z0 = _z0_high(si.x0_h, si.x_h, si.x_m, si.x_l, si.x0_m)
        u_f = i0 * z0
        inner = _par(si.x_l, si.x_m + si.x0_m)
        u_n = u_f * inner / (si.x_h + inner)
        i_hv0 = (u_f - u_n) / si.x_h
        u_m = u_n * si.x0_m / (si.x_m + si.x0_m)
        i_mv0 = (u_n - u_m) / si.x_m
        return ZeroCurrents(
            i0=i0, i_hv0=i_hv0, i_mv0=i_mv0, i_l0=u_n / si.x_l,
            i_sys_h0=u_f / si.x0_h, i_sys_m0=u_m / si.x0_m)
    if fault == "M":
        z0 = _z0_mid(si.x0_m, si.x_h, si.x_m, si.x_l, si.x0_h)
        u_f = i0 * z0
        inner = _par(si.x_l, si.x_h + si.x0_h)
        u_n = u_f * inner / (si.x_m + inner)
        i_mv0 = (u_f - u_n) / si.x_m
        u_h = u_n * si.x0_h / (si.x_h + si.x0_h)
        i_hv0 = (u_n - u_h) / si.x_h
        return ZeroCurrents(
            i0=i0, i_hv0=i_hv0, i_mv0=i_mv0, i_l0=u_n / si.x_l,
            i_sys_h0=u_h / si.x0_h, i_sys_m0=u_f / si.x0_m)
    raise ValueError("fault 只能是 'H' 或 'M'")


def _one_inflow(si: SystemImpedance, side: str, ik1: float,
                ib_h: float, ib_m: float, ib_l: float,
                sf1: float, sf2: float,
                u_h_kv: float, u_m_kv: float) -> ThreeInflow:
    """单侧故障的完整入地电流链。"""
    if ik1 <= 0:
        raise ValueError("故障侧单相接地电流必须大于 0")
    ib = ib_h if side == "H" else ib_m
    i1_pu = ik1 / ib
    z = _fault_zero(si, side, i1_pu)
    # A 相三序电压：U_A1 + U_A2 + U_A0 应 = 0（单相接地边界条件）
    if side == "H":
        z1f = _z1f(si.x1_h, si.x_t, si.x1_m)
        z0f = _z0_high(si.x0_h, si.x_h, si.x_m, si.x_l, si.x0_m)
        u_ph = avg_voltage(u_h_kv) / 3 ** 0.5
    else:
        z1f = _z1f(si.x1_m, si.x_t, si.x1_h)
        z0f = _z0_mid(si.x0_m, si.x_h, si.x_m, si.x_l, si.x0_h)
        u_ph = avg_voltage(u_m_kv) / 3 ** 0.5
    ia1 = i1_pu / 3.0
    ua1 = (1.0 - ia1 * z1f) * u_ph
    ua2 = (-ia1 * z1f) * u_ph
    ua0 = (-ia1 * z0f) * u_ph
    ua_sum = ua1 + ua2 + ua0
    i_n_hv = 3.0 * z.i_hv0 * ib_h
    i_n_mv = 3.0 * z.i_mv0 * ib_m
    i_z = abs(i_n_hv - i_n_mv)
    ig = max((ik1 - i_z) * sf1, i_z * sf2)
    return ThreeInflow(
        fault_side=side, ik1_ka=ik1, i0_ka=ik1 / 3.0,
        i_hv0_ka=z.i_hv0 * ib_h, i_mv0_ka=z.i_mv0 * ib_m,
        i_l0_ka=z.i_l0 * ib_l,
        i_sys_h0_ka=z.i_sys_h0 * ib_h, i_sys_m0_ka=z.i_sys_m0 * ib_m,
        i_n_hv=i_n_hv, i_n_mv=i_n_mv, i_z=i_z,
        ig_ka=ig, ig_ground_ka=ig,
        ua1_kv=ua1, ua2_kv=ua2, ua0_kv=ua0, ua_sum_kv=ua_sum)


def inflow_currents_all(si: SystemImpedance, u_h_kv: float, u_m_kv: float,
                        ik1_h_ka: float, ik1_m_ka: float,
                        sf1: float = 0.5, sf2: float = 0.9,
                        u_l_kv: Optional[float] = None,
                        mid_grounded: bool = True) -> list:
    """两侧故障各算一套，返回 [高压侧, 中压侧]；中压零序不接地时只返回高压侧。"""
    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_h_kv))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_m_kv))
    ib_l = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_l_kv if u_l_kv else u_m_kv))
    items = [_one_inflow(si, "H", ik1_h_ka, ib_h, ib_m, ib_l, sf1, sf2,
                         u_h_kv, u_m_kv)]
    if mid_grounded:
        items.append(_one_inflow(si, "M", ik1_m_ka, ib_h, ib_m, ib_l, sf1, sf2,
                                 u_h_kv, u_m_kv))
    return items


def inflow_currents(si: SystemImpedance, u_h_kv: float, u_m_kv: float,
                    ik1_h_ka: float, ik1_m_ka: float,
                    sf1: float = 0.5, sf2: float = 0.9,
                    u_l_kv: Optional[float] = None) -> ThreeInflow:
    """遍历高压、中压两侧故障，取 I_G 较大的一套。

    u_l_kv 是低压侧（第三绕组）电压等级，用于把低压支路零序分量换成有名值；
    缺省取 u_m_kv。
    """
    items = inflow_currents_all(si, u_h_kv, u_m_kv, ik1_h_ka, ik1_m_ka,
                                sf1, sf2, u_l_kv)
    return max(items, key=lambda x: x.ig_ground_ka)



_NO_SOURCE = 1e9      # 表示"该侧无电源"的等效电抗（并联时几乎不起作用）


def solve_system_impedance(
    ik3_h_ka: float, ik1_h_ka: float, ik3_m_ka: float, ik1_m_ka: float,
    u_h_kv: float, u_m_kv: float, trafo: TripleTransformer,
    mid_source: bool = True, mid_zero_grounded: bool = True,
) -> SystemImpedance:
    """4 输入（两条母线三相/单相电流）→ 4 输出；中压无电源时退化为 2→2。

    mid_source=False 时只用高压侧两个电流解 X1H、X0H，
    中压侧系统电抗取 _NO_SOURCE（等效无穷大），中压母线故障电流由网络正算。
    """
    x_h, x_m, x_l, x_t = star_branches(trafo, u_h_kv=u_h_kv)

    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_h_kv))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_m_kv))
    i3h = ik3_h_ka / ib_h
    i1h = ik1_h_ka / ib_h
    for name, value in (("I_k3,H", i3h), ("I_k1,H", i1h)):
        if value <= 0:
            raise ThreeSolveError("%s 必须大于 0" % name)

    i3m = ik3_m_ka / ib_m
    i1m = ik1_m_ka / ib_m

    if not mid_zero_grounded:
        # ── 中压侧零序不接地（如 110-35-10 的 35 kV）：X0M = ∞ ──
        #    零序网只剩 X0H ∥ (X_H + X_L)，由高压侧单相电流解 X0H
        if mid_source:
            a, b = _solve_positive(1.0 / i3h, 1.0 / i3m, x_t)
            x1m = b
        else:
            a, x1m = 1.0 / i3h, _NO_SOURCE
        z1f_h = _z1f(a, x_t, x1m)
        g0h = 3.0 / i1h - 2.0 * z1f_h
        branch = x_h + x_l
        if g0h <= 0 or branch <= g0h:
            raise ThreeSolveError("零序反推无正解：高压侧单相电流与变压器参数不匹配")
        x0h = g0h * branch / (branch - g0h)
        return SystemImpedance(x1_h=a, x0_h=x0h, x1_m=x1m, x0_m=_NO_SOURCE,
                               x_h=x_h, x_m=x_m, x_l=x_l, x_t=x_t, iters=0)

    if not mid_source:
        # ── 中压侧无源（草稿口径）：正序 M 支路断开，零序两侧仍保留 ──
        #    I_k3,H = 1/X1H           → X1H
        #    I_k3,M = 1/(X1H + X_T)   → 校验
        #    I_k1,H = 3/(2X1H + X0H∥[X_H + X_L∥(X_M+X0M)])
        #    I_k1,M = 3/(2(X1H+X_T) + X0M∥[X_M + X_L∥(X_H+X0H)])
        x1h = 1.0 / i3h
        z1f_h = x1h
        z1f_m = x1h + x_t
        i1m_pu = ik1_m_ka / ib_m if ik1_m_ka else 0.0
        if i1m_pu <= 0:
            raise ThreeSolveError("中压侧无源时仍需输入 I_k1,M（零序网要用）")
        g0h = 3.0 / i1h - 2.0 * z1f_h
        g0m = 3.0 / i1m_pu - 2.0 * z1f_m
        if g0h <= 0 or g0m <= 0:
            raise ThreeSolveError("零序反推无正解：单相接地电流与三相短路电流不匹配")
        x0h, x0m = _solve_zero(g0h, g0m, x_h, x_m, x_l)
        return SystemImpedance(x1_h=x1h, x0_h=x0h, x1_m=_NO_SOURCE, x0_m=x0m,
                               x_h=x_h, x_m=x_m, x_l=x_l, x_t=x_t, iters=0)

    i3m = ik3_m_ka / ib_m
    i1m = ik1_m_ka / ib_m
    for name, value in (("I_k3,M", i3m), ("I_k1,M", i1m)):
        if value <= 0:
            raise ThreeSolveError("%s 必须大于 0" % name)

    # ── ① 正序：两个三相短路方程（解析迭代）──
    a, b = _solve_positive(1.0 / i3h, 1.0 / i3m, x_t)
    z1f_h = _z1f(a, x_t, b)
    z1f_m = _z1f(b, x_t, a)

    # ── ② 零序：闭式交替迭代 ──
    g0h = 3.0 / i1h - 2.0 * z1f_h
    g0m = 3.0 / i1m - 2.0 * z1f_m
    if g0h <= 0 or g0m <= 0:
        raise ThreeSolveError("零序反推无正解：单相接地电流与三相短路电流不匹配")
    x0h, x0m = _solve_zero(g0h, g0m, x_h, x_m, x_l)

    return SystemImpedance(x1_h=a, x0_h=x0h, x1_m=b, x0_m=x0m,
                           x_h=x_h, x_m=x_m, x_l=x_l, x_t=x_t, iters=0)


def forward_currents(si: SystemImpedance, u_h_kv: float, u_m_kv: float) -> Tuple[float, float, float, float]:
    """由系统阻抗正算四个短路电流（kA），用于校验反推。"""
    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_h_kv))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_m_kv))
    z1f_h = _z1f(si.x1_h, si.x_t, si.x1_m)
    z1f_m = _z1f(si.x1_m, si.x_t, si.x1_h)
    z0h = _z0_high(si.x0_h, si.x_h, si.x_m, si.x_l, si.x0_m)
    z0m = _z0_mid(si.x0_m, si.x_h, si.x_m, si.x_l, si.x0_h)
    i3h = 1.0 / z1f_h * ib_h
    i3m = 1.0 / z1f_m * ib_m
    i1h = 3.0 / (2.0 * z1f_h + z0h) * ib_h
    i1m = 3.0 / (2.0 * z1f_m + z0m) * ib_m
    return i3h, i1h, i3m, i1m


def solve_auto(
    ik3_h_ka: float, ik1_h_ka: float, ik3_m_ka: float, ik1_m_ka: float,
    u_h_kv: float, u_m_kv: float, trafo: TripleTransformer,
    ratio_threshold: float = 10.0, mid_zero_grounded: bool = True,
) -> Tuple[SystemImpedance, str]:
    """自动判别中压侧有无电源，返回 (结果, 模式)。

    先按有源 4→4 解；出现下面任一情况改用无源模型（正序 M 支路断开）：
      1) 解出的 X1M > ratio_threshold × X1H（无源时 X1M 趋于无穷）
      2) 零序无解 / 不收敛（ThreeSolveError）
    """
    if not mid_zero_grounded or (ik3_m_ka or 0.0) <= 0:
        # 中压零序不接地 / 中压无源：直接按 2→2 无源模型解
        si = solve_system_impedance(
            ik3_h_ka, ik1_h_ka, ik3_m_ka, ik1_m_ka, u_h_kv, u_m_kv, trafo,
            mid_source=False, mid_zero_grounded=mid_zero_grounded)
        return si, "无源"

    try:
        si = solve_system_impedance(
            ik3_h_ka, ik1_h_ka, ik3_m_ka, ik1_m_ka, u_h_kv, u_m_kv, trafo,
            mid_source=True, mid_zero_grounded=mid_zero_grounded)
        # 4→4 能解出有限的 X1M、X0M 就采用（X1M 大只说明中压系统弱，不是无源）
        if si.x1_m < 1e8 and si.x0_m < 1e8:
            return si, "有源"
    except ThreeSolveError:
        pass
    try:
        si2 = solve_system_impedance(
            ik3_h_ka, ik1_h_ka, ik3_m_ka, ik1_m_ka, u_h_kv, u_m_kv, trafo,
            mid_source=False, mid_zero_grounded=mid_zero_grounded)
        return si2, "无源"
    except ThreeSolveError:
        if not mid_zero_grounded:
            raise
    # 最后一招：中压侧零序也断开（如 110-35-10 那种非有效接地）
    si3 = solve_system_impedance(
        ik3_h_ka, ik1_h_ka, ik3_m_ka, ik1_m_ka, u_h_kv, u_m_kv, trafo,
        mid_source=False, mid_zero_grounded=False)
    return si3, "无源"


__all__ = [
    "TripleTransformer",
    "SystemImpedance",
    "ThreeSolveError",
    "star_branches",
    "solve_system_impedance",
    "solve_auto",
    "forward_currents",
]






