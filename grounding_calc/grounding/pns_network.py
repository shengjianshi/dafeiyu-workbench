# -*- coding: utf-8 -*-
"""正序四节点网络 + 三侧三相短路电流反推（X1/X2/X3）。

拓扑（单台等值变压器，星形分支由三个 Uk 按老方法算）：

        E_H                 E_M
         │                   │
        X1（待求）          X3（待求）
         │                   │
        H ─── X2（待求，联络）─── M
        │                   │
       X_H                 X_M
        └──────── N ────────┘
                   │
                  X_L
                   │
                   L

节点顺序 [H, M, N, L]。电源 E_H/E_M 取 1∠0，经 X1/X3 诺顿注入 J=[1/X1, 1/X3, 0, 0]。
三相短路在某节点 f：令 U_f = 0，删 f 行/列解其余节点电压，再求故障点电流。
"""
from __future__ import annotations

from typing import List, Sequence, Tuple

from .inflow import S_BASE_MVA, avg_voltage
from .three_winding import star_branches

NODE_H, NODE_M, NODE_N, NODE_L = 0, 1, 2, 3


class PositiveSolveError(ValueError):
    """正序反推失败（数据不自洽或不收敛）。"""


def _solve_linear(a: Sequence[Sequence[float]], b: Sequence[float]) -> List[float]:
    """高斯消元（列主元），纯标准库。"""
    n = len(b)
    m = [list(a[i]) + [float(b[i])] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-15:
            raise PositiveSolveError("节点导纳矩阵奇异（阻抗为 0 或自环）")
        if piv != col:
            m[col], m[piv] = m[piv], m[col]
        d = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= d
        for r in range(n):
            if r != col and m[r][col] != 0.0:
                f = m[r][col]
                for j in range(col, n + 1):
                    m[r][j] -= f * m[col][j]
    return [m[i][n] for i in range(n)]


def admittance_matrix(x1: float, x2: float, x3: float,
                      x_h: float, x_m: float, x_l: float) -> List[List[float]]:
    """四节点正序导纳矩阵（含系统支路 X1/X3 到地）。"""
    y = [[0.0] * 4 for _ in range(4)]

    def branch(i: int, j: int, x: float) -> None:
        g = 1.0 / x
        y[i][i] += g
        y[j][j] += g
        y[i][j] -= g
        y[j][i] -= g

    y[NODE_H][NODE_H] += 1.0 / x1      # 高压系统到地
    y[NODE_M][NODE_M] += 1.0 / x3      # 中压系统到地
    branch(NODE_H, NODE_M, x2)         # 高中压联络
    branch(NODE_H, NODE_N, x_h)        # 变压器高压支路
    branch(NODE_M, NODE_N, x_m)
    branch(NODE_N, NODE_L, x_l)
    return y


def short_current(fault: int, x1: float, x2: float, x3: float,
                  x_h: float, x_m: float, x_l: float) -> float:
    """三相金属性短路在 fault 节点，返回故障点电流（标幺）。"""
    y = admittance_matrix(x1, x2, x3, x_h, x_m, x_l)
    j = [1.0 / x1, 1.0 / x3, 0.0, 0.0]
    nodes = [i for i in range(4) if i != fault]
    a = [[y[i][j2] for j2 in nodes] for i in nodes]
    b = [j[i] for i in nodes]
    u_red = _solve_linear(a, b)
    u = [0.0] * 4
    for idx, node in enumerate(nodes):
        u[node] = u_red[idx]
    return j[fault] - sum(y[fault][other] * u[other]
                          for other in range(4) if other != fault)


def theoretical_currents(x1: float, x2: float, x3: float,
                         x_h: float, x_m: float, x_l: float) -> Tuple[float, float, float]:
    """三侧三相短路电流（标幺）：H、M、L。"""
    return (short_current(NODE_H, x1, x2, x3, x_h, x_m, x_l),
            short_current(NODE_M, x1, x2, x3, x_h, x_m, x_l),
            short_current(NODE_L, x1, x2, x3, x_h, x_m, x_l))


def _residual(p: Sequence[float], target: Sequence[float],
              x_h: float, x_m: float, x_l: float) -> List[float]:
    x1, x2, x3 = p
    calc = theoretical_currents(x1, x2, x3, x_h, x_m, x_l)
    return [calc[i] - target[i] for i in range(3)]


def solve_positive(i3_h_ka: float, i3_m_ka: float, i3_l_ka: float,
                   u_h_kv: float, u_m_kv: float, u_l_kv: float,
                   trafo, max_iter: int = 80):
    """由三侧三相短路电流反推 X1（高压系统）、X2（联络）、X3（中压系统）。

    返回 dict: x1/x2/x3、残差、迭代次数；不收敛抛 PositiveSolveError。
    """
    for name, v in (("I_k3,H", i3_h_ka), ("I_k3,M", i3_m_ka), ("I_k3,L", i3_l_ka)):
        if v <= 0:
            raise PositiveSolveError("%s 必须大于 0" % name)

    x_h, x_m, x_l, _x_t = star_branches(trafo, u_h_kv=u_h_kv)
    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_h_kv))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_m_kv))
    ib_l = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_l_kv))
    target = (i3_h_ka / ib_h, i3_m_ka / ib_m, i3_l_ka / ib_l)

    # 初始估计：两侧系统阻抗先按单侧电流粗估，联络给几个量级试
    seeds = []
    for x1_scale in (0.5, 1.0):
        for x2_scale in (0.5, 2.0, 10.0, 0.1):
            x1 = x1_scale / target[0]
            x3 = x1_scale / target[1]
            x2 = x2_scale * max(x1, x3)
            seeds.append((x1, x2, x3))

    best = None
    for seed in seeds:
        p = list(seed)
        ok = False
        for _ in range(max_iter):
            r = _residual(p, target, x_h, x_m, x_l)
            norm = sum(v * v for v in r)
            if norm < 1e-16:
                ok = True
                break
            # 数值雅可比 3×3
            jac = [[0.0] * 3 for _ in range(3)]
            for k in range(3):
                step = max(abs(p[k]) * 1e-6, 1e-12)
                q = list(p)
                q[k] += step
                rq = _residual(q, target, x_h, x_m, x_l)
                for i in range(3):
                    jac[i][k] = (rq[i] - r[i]) / step
            try:
                delta = _solve_linear(jac, [-v for v in r])
            except PositiveSolveError:
                break
            # 阻尼：步长不超过当前值的 50%
            scale = 1.0
            for k in range(3):
                if abs(delta[k]) > 0.5 * abs(p[k]):
                    scale = min(scale, 0.5 * abs(p[k]) / abs(delta[k]))
            p = [max(p[k] + scale * delta[k], 1e-9) for k in range(3)]
        r = _residual(p, target, x_h, x_m, x_l)
        norm = sum(v * v for v in r)
        if best is None or norm < best[0]:
            best = (norm, list(p), r, ok)

    norm, p, r, ok = best
    if norm > 1e-8:
        raise PositiveSolveError("正序反推不收敛：三侧三相短路电流与变压器参数不自洽"
                                 "（残差 %.2e）" % norm)
    return {
        "x1": p[0], "x2": p[1], "x3": p[2],
        "residual": r, "norm": norm, "converged": ok,
        "x_h": x_h, "x_m": x_m, "x_l": x_l, "target": target,
    }


__all__ = [
    "PositiveSolveError",
    "admittance_matrix",
    "short_current",
    "theoretical_currents",
    "solve_positive",
]
