# -*- coding: utf-8 -*-
"""正序网络 + 三侧三相短路电流反推（X1 = 高压系统、X2 = 联络、X3 = 中压系统）。

拓扑（每台变压器一条独立星形支路，N 台并联；低压侧彼此不连，k3 取第 1 台）：

        E_H                     E_M
         │                       │
        X1（待求）              X3（待求）
         │                       │
        H ────── X2（待求，联络）──── M
        │                       │
       X_H,i                   X_M,i      （第 i 台）
         └──────── N_i ─────────┘
                    │
                  X_L,i
                    │
                   L_i          （各台独立，不连一起）

节点顺序 [H, M, N_1, L_1, N_2, L_2, …]，地作参考。
电源 E_H/E_M 取 1∠0，经 X1/X3 诺顿注入。
三相短路在节点 f：令 U_f = 0，删 f 行/列解其余节点电压，故障点电流
I_f = J_f − Σ_{j≠f} Y_fj · U_j。
"""
from __future__ import annotations

from dataclasses import replace
from typing import List, Sequence, Tuple

from .inflow import S_BASE_MVA, avg_voltage
from .three_winding import star_branches

NODE_H, NODE_M = 0, 1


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


def unit_branches(trafo, u_h_kv=None) -> List[Tuple[float, float, float]]:
    """单台变压器的星形支路 [(X_H, X_M, X_L)]（铭牌按单台容量，折算到主分接基准）。"""
    unit = replace(trafo, count=1)
    x_h, x_m, x_l, _x_t = star_branches(unit, u_h_kv=u_h_kv)
    return [(x_h, x_m, x_l)]


def trafo_branches(trafo, u_h_kv=None) -> List[Tuple[float, float, float]]:
    """N 台并联：一条支路对应一台（每台参数相同）。"""
    return unit_branches(trafo, u_h_kv) * int(trafo.count)


ZERO_EPS = 1e-12


def _node_map(x2: float, branches: Sequence[Tuple[float, float, float]]) -> List[int]:
    """零阻抗支路（|X| ≤ ZERO_EPS）按节点合并：返回 原始节点 → 合并后节点号。"""
    n = len(branches)
    size = 2 + 2 * n
    parent = list(range(size))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    if abs(x2) <= ZERO_EPS:
        union(NODE_H, NODE_M)
    for i, (x_h, x_m, x_l) in enumerate(branches):
        n_node, l_node = 2 + 2 * i, 3 + 2 * i
        if abs(x_h) <= ZERO_EPS:
            union(NODE_H, n_node)
        if abs(x_m) <= ZERO_EPS:
            union(NODE_M, n_node)
        if abs(x_l) <= ZERO_EPS:
            union(n_node, l_node)
    roots = {}
    cmap: List[int] = []
    for i in range(size):
        r = find(i)
        if r not in roots:
            roots[r] = len(roots)
        cmap.append(roots[r])
    return cmap


def admittance_matrix(x1: float, x2: float, x3: float,
                      branches: Sequence[Tuple[float, float, float]]
                      ) -> List[List[float]]:
    """正序节点导纳矩阵；branches = [(X_H, X_M, X_L), ...] 每台一条。

    X=0 的支路（如三绕组星形等值 X_M=0）按节点合并处理，不会除零。
    """
    cmap = _node_map(x2, branches)
    m = max(cmap) + 1
    y = [[0.0] * m for _ in range(m)]

    def branch(i: int, j: int, x: float) -> None:
        a, b = cmap[i], cmap[j]
        if a == b:
            return
        g = 1.0 / x
        y[a][a] += g
        y[b][b] += g
        y[a][b] -= g
        y[b][a] -= g

    y[cmap[NODE_H]][cmap[NODE_H]] += 1.0 / x1
    y[cmap[NODE_M]][cmap[NODE_M]] += 1.0 / x3
    if abs(x2) > ZERO_EPS:
        branch(NODE_H, NODE_M, x2)
    for i, (x_h, x_m, x_l) in enumerate(branches):
        n_node, l_node = 2 + 2 * i, 3 + 2 * i
        if abs(x_h) > ZERO_EPS:
            branch(NODE_H, n_node, x_h)
        if abs(x_m) > ZERO_EPS:
            branch(NODE_M, n_node, x_m)
        if abs(x_l) > ZERO_EPS:
            branch(n_node, l_node, x_l)
    return y


def short_current(fault: int, x1: float, x2: float, x3: float,
                  branches: Sequence[Tuple[float, float, float]]) -> float:
    """三相金属性短路在 fault 节点，返回故障点电流（标幺）。"""
    cmap = _node_map(x2, branches)
    y = admittance_matrix(x1, x2, x3, branches)
    size = len(y)
    j = [0.0] * size
    j[cmap[NODE_H]] += 1.0 / x1
    j[cmap[NODE_M]] += 1.0 / x3
    f = cmap[fault]
    nodes = [i for i in range(size) if i != f]
    a = [[y[i][k] for k in nodes] for i in nodes]
    b = [j[i] for i in nodes]
    u_red = _solve_linear(a, b)
    u = [0.0] * size
    for idx, node in enumerate(nodes):
        u[node] = u_red[idx]
    return j[f] - sum(y[f][other] * u[other]
                      for other in range(size) if other != f)


def theoretical_currents(x1: float, x2: float, x3: float,
                         branches: Sequence[Tuple[float, float, float]]
                         ) -> Tuple[float, float, float]:
    """三侧三相短路电流（标幺）：H、M、第 1 台低压 L_1。"""
    return (short_current(NODE_H, x1, x2, x3, branches),
            short_current(NODE_M, x1, x2, x3, branches),
            short_current(3, x1, x2, x3, branches))


def _residual(p: Sequence[float], target: Sequence[float],
              branches: Sequence[Tuple[float, float, float]]) -> List[float]:
    x1, x2, x3 = p
    calc = theoretical_currents(x1, x2, x3, branches)
    return [calc[i] - target[i] for i in range(3)]


def solve_positive(i3_h_ka: float, i3_m_ka: float, i3_l_ka: float,
                   u_h_kv: float, u_m_kv: float, u_l_kv: float,
                   trafo, max_iter: int = 80, mid_source: bool = True):
    """由三侧三相短路电流反推 X1（高压系统）、X2（联络）、X3（中压系统）。

    trafo.count > 1 时每台独立星形支路进矩阵，低压侧彼此不连（k3 取第 1 台）。
    返回 dict: x1/x2/x3、残差、迭代次数；不收敛抛 PositiveSolveError。
    """
    for name, v in (("I_k3,H", i3_h_ka), ("I_k3,M", i3_m_ka), ("I_k3,L", i3_l_ka)):
        if v <= 0:
            raise PositiveSolveError("%s 必须大于 0" % name)

    branches = trafo_branches(trafo, u_h_kv=u_h_kv)
    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_h_kv))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_m_kv))
    ib_l = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_l_kv))
    target = (i3_h_ka / ib_h, i3_m_ka / ib_m, i3_l_ka / ib_l)

    if not mid_source:
        # 中压无源：X3 = ∞，未知 [X1, X2]，用高压、低压两个三相电流拟合
        x3_inf = 1e9
        target2 = (i3_h_ka / ib_h, i3_l_ka / ib_l)
        def res2(p):
            calc = theoretical_currents(p[0], p[1], x3_inf, branches)
            return [calc[0] - target2[0], calc[2] - target2[1]]
        seeds2 = []
        for scale in (0.1, 0.5, 1.0, 3.0, 10.0):
            for r in (0.1, 1.0, 10.0, 100.0):
                seeds2.append([scale / target2[0], r * scale / target2[0]])
        best2 = None
        for seed in seeds2:
            p = list(seed)
            for _ in range(max_iter):
                rr = res2(p)
                nrm = sum(v * v for v in rr)
                if nrm < 1e-18:
                    break
                jac = [[0.0, 0.0], [0.0, 0.0]]
                for c in range(2):
                    step = max(abs(p[c]) * 1e-6, 1e-12)
                    q = list(p); q[c] += step
                    rq = res2(q)
                    for i in range(2):
                        jac[i][c] = (rq[i] - rr[i]) / step
                try:
                    delta = _solve_linear(jac, [-v for v in rr])
                except PositiveSolveError:
                    break
                tt = 1.0
                for c in range(2):
                    if abs(delta[c]) > 0.8 * abs(p[c]):
                        tt = min(tt, 0.8 * abs(p[c]) / abs(delta[c]))
                ok = False
                for _t in range(12):
                    cand = [max(p[c] + tt * delta[c], 1e-9) for c in range(2)]
                    rc = res2(cand)
                    if sum(v * v for v in rc) < nrm:
                        p = cand; ok = True; break
                    tt *= 0.5
                if not ok:
                    break
            rr = res2(p)
            nrm = sum(v * v for v in rr)
            if best2 is None or nrm < best2[0]:
                best2 = (nrm, list(p), rr)
        rel2 = 1e99
        if best2 is not None:
            rel2 = max(abs(best2[2][i]) / max(abs(target2[i]), 1e-30) for i in range(2))
        if best2 is None or (best2[0] > 1e-8 and rel2 > 1e-4):
            raise PositiveSolveError(
                "正序反推不收敛（中压无源）：三侧三相短路电流与变压器参数不自洽"
                "（残差 %.2e，相对 %.2e）"
                % (best2[0] if best2 else 1e99, rel2))
        return {"x1": best2[1][0], "x2": best2[1][1], "x3": x3_inf,
                "residual": best2[2], "norm": best2[0], "rel": rel2, "converged": True,
                "branches": branches, "target": target2, "mid_source": False}

    seeds = []
    for scale in (0.2, 0.5, 1.0, 2.0, 5.0):
        for x2_scale in (0.05, 0.2, 0.5, 2.0, 10.0, 50.0, 1e3, 1e4, 1e6):
            x1 = scale / target[0]
            x3 = scale / target[1]
            x2 = x2_scale * max(x1, x3)
            seeds.append((x1, x2, x3))

    best = None
    for seed in seeds:
        p = list(seed)
        ok = False
        for _ in range(max_iter):
            r = _residual(p, target, branches)
            norm = sum(v * v for v in r)
            if norm < 1e-16:
                ok = True
                break
            jac = [[0.0] * 3 for _ in range(3)]
            for k in range(3):
                step = max(abs(p[k]) * 1e-6, 1e-12)
                q = list(p)
                q[k] += step
                rq = _residual(q, target, branches)
                for i in range(3):
                    jac[i][k] = (rq[i] - r[i]) / step
            try:
                delta = _solve_linear(jac, [-v for v in r])
            except PositiveSolveError:
                break
            t = 1.0
            for k in range(3):
                if abs(delta[k]) > 0.8 * abs(p[k]):
                    t = min(t, 0.8 * abs(p[k]) / abs(delta[k]))
            accepted = False
            for _try in range(12):
                cand = [max(p[k] + t * delta[k], 1e-9) for k in range(3)]
                rc = _residual(cand, target, branches)
                if sum(v * v for v in rc) < norm:
                    p = cand
                    accepted = True
                    break
                t *= 0.5
            if not accepted:
                break
        r = _residual(p, target, branches)
        norm = sum(v * v for v in r)
        if best is None or norm < best[0]:
            best = (norm, list(p), r, ok)

    norm, p, r, ok = best
    rel = max(abs(r[i]) / max(abs(target[i]), 1e-30) for i in range(3))
    if norm > 1e-8 and rel > 1e-4:
        raise PositiveSolveError("正序反推不收敛：三侧三相短路电流与变压器参数不自洽"
                                 "（残差 %.2e，相对 %.2e）" % (norm, rel))
    return {
        "x1": p[0], "x2": p[1], "x3": p[2],
        "residual": r, "norm": norm, "rel": rel, "converged": ok,
        "branches": branches, "target": target, "mid_source": True,
    }


__all__ = [
    "PositiveSolveError",
    "unit_branches",
    "trafo_branches",
    "admittance_matrix",
    "short_current",
    "theoretical_currents",
    "solve_positive",
]


def solve_positive_auto(i3_h_ka, i3_m_ka, i3_l_ka,
                        u_h_kv, u_m_kv, u_l_kv, trafo, max_iter=80):
    """先按中压有源解；若解出的 X3 极大（中压无源/联络极弱）或无解，则按中压无源重解。

    返回 dict，含 mode 字段（"有源"/"无源"）。
    """
    try:
        r = solve_positive(i3_h_ka, i3_m_ka, i3_l_ka, u_h_kv, u_m_kv, u_l_kv,
                           trafo, max_iter=max_iter, mid_source=True)
        if r["x3"] <= 1e4 * max(r["x1"], r["x2"], 1e-9):
            r = dict(r, mode="有源")
            return r
    except PositiveSolveError:
        pass
    r2 = solve_positive(i3_h_ka, i3_m_ka, i3_l_ka, u_h_kv, u_m_kv, u_l_kv,
                        trafo, max_iter=max_iter, mid_source=False)
    r2 = dict(r2, mode="无源")
    return r2


__all__ += ["solve_positive_auto"]
