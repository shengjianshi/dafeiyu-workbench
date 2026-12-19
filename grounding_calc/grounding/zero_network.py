# -*- coding: utf-8 -*-
"""零序网络：X5 步进，每档解 X4/X6（两个单相电流方程），汇总取最大 I_G。

零序网（N 台，节点 [H, M, N1 … Nn]）：

        X4（H 系统零序）                   X6（M 系统零序）
          │                                 │
          H ──────── X5（高中压联络零序，步进）─── M
          │                                 │
        X_H,i                             X_M,i      （每台）
          └──────── N_i ───────────────────┘
                     │
                   X_L,i  （d 接，零序经 X_L 入地）
                     │
                    地

零阻抗支路（如三绕组星形等值 X_M=0）按节点合并处理，不会除零。
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .inflow import S_BASE_MVA, avg_voltage
from .pns_network import PositiveSolveError, _solve_linear

SF1_DEFAULT = 0.5
SF2_DEFAULT = 0.9
ZERO_EPS = 1e-12


class ZeroSolveError(ValueError):
    """零序反推失败（矩阵奇异 / 不收敛）。"""


def _inverse(y: Sequence[Sequence[float]]) -> List[List[float]]:
    n = len(y)
    aug = [list(row) + [1.0 if i == j else 0.0 for j in range(n)]
           for i, row in enumerate(y)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-15:
            raise ZeroSolveError("节点导纳矩阵奇异")
        aug[col], aug[piv] = aug[piv], aug[col]
        d = aug[col][col]
        aug[col] = [v / d for v in aug[col]]
        for r in range(n):
            if r != col and aug[r][col]:
                f = aug[r][col]
                aug[r] = [a - f * b for a, b in zip(aug[r], aug[col])]
    return [row[n:] for row in aug]


def _merge_map(size: int, edges) -> Tuple[List[int], int]:
    """零阻抗支路（|X| ≤ ZERO_EPS）合并节点；返回 (cmap, 合并后节点数)。"""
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

    for i, j, x in edges:
        if abs(x) <= ZERO_EPS:
            union(i, j)
    roots = {}
    cmap = []
    for i in range(size):
        r = find(i)
        if r not in roots:
            roots[r] = len(roots)
        cmap.append(roots[r])
    return cmap, len(roots)


def _guard(x: float) -> float:
    return x if abs(x) > ZERO_EPS else ZERO_EPS


def _pos_system(x1, x2, x3, branches):
    """正序去源网络（节点 [H, M, N_i]；X_L 端 L 浮空不参与）。返回 (y, cmap)。"""
    n = len(branches)
    size = 2 + n
    edges = [(0, 1, x2)]
    for i, (x_h, x_m, _x_l) in enumerate(branches):
        edges.append((0, 2 + i, x_h))
        edges.append((1, 2 + i, x_m))
    cmap, m = _merge_map(size, edges)
    y = [[0.0] * m for _ in range(m)]

    def add(i, j, x):
        a, b = cmap[i], cmap[j]
        if a == b:
            return
        g = 1.0 / x
        y[a][a] += g
        y[b][b] += g
        y[a][b] -= g
        y[b][a] -= g

    y[cmap[0]][cmap[0]] += 1.0 / x1
    y[cmap[1]][cmap[1]] += 1.0 / x3
    for i, j, x in edges:
        if abs(x) > ZERO_EPS:
            add(i, j, x)
    return y, cmap


def positive_admittance(x1: float, x2: float, x3: float,
                        branches: Sequence[Tuple[float, float, float]]) -> List[List[float]]:
    """正序去源网络（节点 [H, M, N_i]；X_L 端 L 浮空不参与）。"""
    return _pos_system(x1, x2, x3, branches)[0]


def _z1_hm(x1, x2, x3, branches):
    y, cmap = _pos_system(x1, x2, x3, branches)
    inv = _inverse(y)
    return inv[cmap[0]][cmap[0]], inv[cmap[1]][cmap[1]]


def _zero_system(x4, x5, x6, branches):
    """零序网络（节点 [H, M, N_i]；星点经 X_L 入地）。返回 (y, cmap)。"""
    n = len(branches)
    size = 2 + n
    edges = [(0, 1, x5)]
    for i, (x_h, x_m, _x_l) in enumerate(branches):
        edges.append((0, 2 + i, x_h))
        edges.append((1, 2 + i, x_m))
    cmap, m = _merge_map(size, edges)
    y = [[0.0] * m for _ in range(m)]

    def add(i, j, x):
        a, b = cmap[i], cmap[j]
        if a == b:
            return
        g = 1.0 / x
        y[a][a] += g
        y[b][b] += g
        y[a][b] -= g
        y[b][a] -= g

    y[cmap[0]][cmap[0]] += 1.0 / x4
    y[cmap[1]][cmap[1]] += 1.0 / x6
    for i, (x_h, x_m, x_l) in enumerate(branches):
        y[cmap[2 + i]][cmap[2 + i]] += 1.0 / _guard(x_l)
    for i, j, x in edges:
        if abs(x) > ZERO_EPS:
            add(i, j, x)
    return y, cmap


def zero_admittance(x4: float, x5: float, x6: float,
                    branches: Sequence[Tuple[float, float, float]]) -> List[List[float]]:
    """零序网络（节点 [H, M, N_i]；星点经 X_L 入地）。"""
    return _zero_system(x4, x5, x6, branches)[0]


def driving_point(y: Sequence[Sequence[float]], node: int) -> float:
    """从 node 看进去的等值阻抗（节点阻抗矩阵对角元）。"""
    inv = _inverse(y)
    return inv[node][node]


def _z0_hm(x4, x5, x6, branches):
    y, cmap = _zero_system(x4, x5, x6, branches)
    inv = _inverse(y)
    return inv[cmap[0]][cmap[0]], inv[cmap[1]][cmap[1]]


def _fit_x4_x6(x5, branches, z1_h, z1_m, target_h, target_m):
    """给定 X5，解 (X4, X6) 使两单相电流匹配；返回 (rel, [x4, x6]) 或 None。"""
    def residual(p):
        x4, x6 = p
        if x4 <= 0 or x6 <= 0:
            return None
        try:
            z0_h, z0_m = _z0_hm(x4, x5, x6, branches)
        except (ZeroSolveError, PositiveSolveError):
            return None
        return [3.0 / (2.0 * z1_h + z0_h) - target_h,
                3.0 / (2.0 * z1_m + z0_m) - target_m]

    z_est = max(3.0 / target_h - 2.0 * z1_h, 3.0 / target_m - 2.0 * z1_m, 1e-6)
    seeds = []
    for s in (0.1, 0.3, 1.0, 3.0, 10.0):
        for ratio in (0.3, 1.0, 3.0):
            seeds.append([z_est * s, z_est * s * ratio])
    # 粗网格兜底
    grid_best = (1e99, None)
    for e4 in range(-40, -3, 3):
        x4g = 10.0 ** (e4 / 10.0)
        for e6 in range(-40, -3, 3):
            x6g = 10.0 ** (e6 / 10.0)
            try:
                z0_h, z0_m = _z0_hm(x4g, x5, x6g, branches)
            except (ZeroSolveError, PositiveSolveError):
                continue
            ih = 3.0 / (2.0 * z1_h + z0_h)
            im = 3.0 / (2.0 * z1_m + z0_m)
            relg = abs(ih - target_h) / target_h + abs(im - target_m) / target_m
            if relg < grid_best[0]:
                grid_best = (relg, [x4g, x6g])
    if grid_best[1] is not None:
        seeds.insert(0, grid_best[1])

    best = (1e99, None)
    for seed in seeds:
        p = list(seed)
        for _ in range(80):
            r = residual(p)
            if r is None:
                break
            norm = sum(v * v for v in r)
            jac = [[0.0] * 2 for _ in range(2)]
            for c in range(2):
                step = max(abs(p[c]) * 1e-6, 1e-12)
                q = list(p)
                q[c] += step
                rq = residual(q)
                if rq is None:
                    break
                for i in range(2):
                    jac[i][c] = (rq[i] - r[i]) / step
            try:
                delta = _solve_linear(jac, [-v for v in r])
            except PositiveSolveError:
                break
            tt = 1.0
            for c in range(2):
                if abs(delta[c]) > 0.8 * abs(p[c]):
                    tt = min(tt, 0.8 * abs(p[c]) / abs(delta[c]))
            accepted = False
            for _try in range(12):
                cand = [max(p[c] + tt * delta[c], 1e-9) for c in range(2)]
                rc = residual(cand)
                if rc is not None and sum(v * v for v in rc) < norm:
                    p = cand
                    accepted = True
                    break
                tt *= 0.5
            if not accepted:
                break
        r = residual(p)
        if r is None:
            continue
        rel = abs(r[0]) / target_h + abs(r[1]) / target_m
        if rel < best[0]:
            best = (rel, p[:])
        if rel < 1e-12:
            break
    return best if best[1] is not None else None


def solve_zero_network(i3_h_ka: float, i1_h_ka: float, i3_m_ka: float, i1_m_ka: float,
                       i3_l_ka: float, u_h_kv: float, u_m_kv: float, u_l_kv: float,
                       x1: float, x2: float, x3: float,
                       branches: Sequence[Tuple[float, float, float]],
                       x5_values: Optional[Sequence[float]] = None,
                       sf1: float = SF1_DEFAULT, sf2: float = SF2_DEFAULT):
    """X5 步进：每档解 X4/X6，算两侧 I_G 取大，最后取所有档的最大值。"""
    if x5_values is None:
        x5_values = ([round(10.0 ** (e / 10.0), 6) for e in range(-40, 41)]
                     + [1e9])      # 含 1e9（联络极弱/断开）

    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_h_kv))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_m_kv))
    target_h = i1_h_ka / ib_h
    target_m = i1_m_ka / ib_m

    z1_h, z1_m = _z1_hm(x1, x2, x3, branches)

    rows = []
    best = None
    for x5 in x5_values:
        fit = _fit_x4_x6(x5, branches, z1_h, z1_m, target_h, target_m)
        if fit is None:
            rows.append(dict(x5=x5, ok=False))
            continue
        rel, p = fit
        x4, x6 = p
        ok = rel < 1e-6
        side_best = None
        for side in ("H", "M"):
            item = _side_inflow(side, x4, x5, x6, branches, x1, x2, x3,
                                ib_h, ib_m, target_h, target_m,
                                i1_h_ka, i1_m_ka, sf1, sf2)
            if side_best is None or item["ig"] > side_best["ig"]:
                side_best = item
        row = dict(x5=x5, ok=ok, rel=rel, x4=x4, x6=x6,
                   side=side_best["side"], ig=side_best["ig"],
                   i_n_hv=side_best["i_n_hv"], i_n_mv=side_best["i_n_mv"],
                   i_z=side_best["i_z"], ik1=side_best["ik1"])
        rows.append(row)
        if ok and (best is None or row["ig"] > best["ig"]):
            best = row
    return {"x5_rows": rows, "best": best, "z1_h": z1_h, "z1_m": z1_m}


def _side_inflow(side, x4, x5, x6, branches, x1, x2, x3,
                 ib_h, ib_m, target_h, target_m, i1_h_ka, i1_m_ka, sf1, sf2):
    y0, cmap0 = _zero_system(x4, x5, x6, branches)
    inv0 = _inverse(y0)
    h0, m0 = cmap0[0], cmap0[1]
    fault = h0 if side == "H" else m0
    z0 = inv0[fault][fault]
    y1, cmap1 = _pos_system(x1, x2, x3, branches)
    inv1 = _inverse(y1)
    f1 = cmap1[0] if side == "H" else cmap1[1]
    z1 = inv1[f1][f1]
    ik1_pu = 3.0 / (2.0 * z1 + z0)
    i0 = ik1_pu / 3.0
    n = len(y0)
    j = [0.0] * n
    j[fault] = i0
    u = [sum(inv0[r][c] * j[c] for c in range(n)) for r in range(n)]

    sum_h = 0.0
    sum_m = 0.0
    for i, (x_h, x_m, x_l) in enumerate(branches):
        node = 2 + i
        nh = cmap0[node]
        if abs(x_h) > ZERO_EPS and abs(x_m) > ZERO_EPS:
            ih = (u[h0] - u[nh]) / x_h
            im = (u[m0] - u[nh]) / x_m
        elif abs(x_h) > ZERO_EPS:          # X_M = 0（N 与 M 合并），用 N 节点 KCL
            ih = (u[h0] - u[nh]) / x_h
            im = u[nh] / _guard(x_l) - ih
        elif abs(x_m) > ZERO_EPS:          # X_H = 0（N 与 H 合并），用 N 节点 KCL
            im = (u[m0] - u[nh]) / x_m
            ih = u[nh] / _guard(x_l) - im
        else:
            ih = 0.0
            im = 0.0
        sum_h += ih
        sum_m += im
    i_n_hv = abs(3.0 * sum_h * ib_h)
    i_n_mv = abs(3.0 * sum_m * ib_m)
    i_z = abs(i_n_hv - i_n_mv)
    ik1 = (i1_h_ka if side == "H" else i1_m_ka)
    ig = max((ik1 - i_z) * sf1, i_z * sf2)
    return dict(side=side, ig=ig, i_n_hv=i_n_hv, i_n_mv=i_n_mv,
                i_z=i_z, ik1=ik1, z0=z0, z1=z1, ik1_pu=ik1_pu)


__all__ = [
    "ZeroSolveError",
    "positive_admittance",
    "zero_admittance",
    "driving_point",
    "solve_zero_network",
]
