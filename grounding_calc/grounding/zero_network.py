# -*- coding: utf-8 -*-
"""零序网络 + 约束 X6/X3 步进反推（与正序同一套节点矩阵思路）。

零序网（N 台，节点 [H, M, N1 … Nn]）：

        X4（H 系统零序，待求）           X6（M 系统零序，待求）
          │                                 │
          H ──────── X5（高中压联络零序，待求）─── M
          │                                 │
        X_H,i                             X_M,i      （每台）
          └──────── N_i ───────────────────┘
                     │
                   X_L,i  （d 接，零序经 X_L 入地）
                     │
                    地

单相接地电流（H / M 侧）：
    I_k1* = 3 / (2·Z1_ff + Z0_ff)
Z1_ff 由正序去源网络（X1/X2/X3 已知）求，Z0_ff 由零序网络求。
约束：X6 = k·X3，k 从 1.0 步进到 3.0（0.1 一档），每档解 X4/X5（两个单相方程），
再算该档 I_G，最后取所有档中的最大值。
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .inflow import S_BASE_MVA, avg_voltage
from .pns_network import PositiveSolveError, _solve_linear

SF1_DEFAULT = 0.5
SF2_DEFAULT = 0.9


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


def _branch(y: List[List[float]], i: int, j: int, x: float) -> None:
    g = 1.0 / x
    y[i][i] += g
    y[j][j] += g
    y[i][j] -= g
    y[j][i] -= g


def positive_admittance(x1: float, x2: float, x3: float,
                        branches: Sequence[Tuple[float, float, float]]) -> List[List[float]]:
    """正序去源网络（节点 [H, M, N_i]；X_L 端 L 浮空不参与）。"""
    n = len(branches)
    size = 2 + n
    y = [[0.0] * size for _ in range(size)]
    y[0][0] += 1.0 / x1
    y[1][1] += 1.0 / x3
    _branch(y, 0, 1, x2)
    for i, (x_h, x_m, _x_l) in enumerate(branches):
        _branch(y, 0, 2 + i, x_h)
        _branch(y, 1, 2 + i, x_m)
    return y


def zero_admittance(x4: float, x5: float, x6: float,
                    branches: Sequence[Tuple[float, float, float]]) -> List[List[float]]:
    """零序网络（节点 [H, M, N_i]；星点经 X_L 入地）。"""
    n = len(branches)
    size = 2 + n
    y = [[0.0] * size for _ in range(size)]
    y[0][0] += 1.0 / x4
    y[1][1] += 1.0 / x6
    _branch(y, 0, 1, x5)
    for i, (x_h, x_m, x_l) in enumerate(branches):
        _branch(y, 0, 2 + i, x_h)
        _branch(y, 1, 2 + i, x_m)
        y[2 + i][2 + i] += 1.0 / x_l
    return y


def driving_point(y: Sequence[Sequence[float]], node: int) -> float:
    """从 node 看进去的等值阻抗（节点阻抗矩阵对角元）。"""
    inv = _inverse(y)
    return inv[node][node]


def solve_zero_network(i3_h_ka: float, i1_h_ka: float, i3_m_ka: float, i1_m_ka: float,
                       i3_l_ka: float, u_h_kv: float, u_m_kv: float, u_l_kv: float,
                       x1: float, x2: float, x3: float,
                       branches: Sequence[Tuple[float, float, float]],
                       k_values: Optional[Sequence[float]] = None,
                       sf1: float = SF1_DEFAULT, sf2: float = SF2_DEFAULT):
    """在约束 X6/X3 = k 下反推零序网络并逐档算 I_G。

    返回 dict：k、x4、x5、x6 以及 max IG 对应的各量。
    """
    if k_values is None:
        k_values = [round(1.0 + 0.1 * i, 1) for i in range(21)]

    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_h_kv))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_m_kv))
    ib_l = S_BASE_MVA / (3 ** 0.5 * avg_voltage(u_l_kv))
    target_h = i1_h_ka / ib_h
    target_m = i1_m_ka / ib_m

    y1 = positive_admittance(x1, x2, x3, branches)
    inv1 = _inverse(y1)
    z1_h = inv1[0][0]
    z1_m = inv1[1][1]

    rows = []
    best = None
    for k_ratio in k_values:
        x6 = k_ratio * x3

        def residual(p):
            x4, x5 = p
            if x4 <= 0 or x5 <= 0:
                return None
            y0 = zero_admittance(x4, x5, x6, branches)
            inv0 = _inverse(y0)
            z0_h = inv0[0][0]
            z0_m = inv0[1][1]
            return [3.0 / (2.0 * z1_h + z0_h) - target_h,
                    3.0 / (2.0 * z1_m + z0_m) - target_m]

        # 初值：按两侧单相电流粗估零序阻抗，再给几组
        z_est = max(3.0 / target_h - 2.0 * z1_h, 3.0 / target_m - 2.0 * z1_m, 1e-6)
        seeds = []
        for s in (0.3, 1.0, 3.0, 10.0):
            for ratio in (0.2, 1.0, 5.0):
                seeds.append([z_est * s, z_est * s * ratio])
        # 粗网格兜底（X4、X5 跨数量级）
        grid_best = (1e99, None)
        for e4 in range(-40, -5, 2):
            x4g = 10.0 ** (e4 / 10.0)
            for e5 in range(-60, -3, 5):
                x5g = 10.0 ** (e5 / 10.0)
                try:
                    inv0 = _inverse(zero_admittance(x4g, x5g, x6, branches))
                except ZeroSolveError:
                    continue
                ih = 3.0 / (2.0 * z1_h + inv0[0][0])
                im = 3.0 / (2.0 * z1_m + inv0[1][1])
                relg = abs(ih - target_h) / target_h + abs(im - target_m) / target_m
                if relg < grid_best[0]:
                    grid_best = (relg, [x4g, x5g])
        if grid_best[1] is not None:
            seeds.insert(0, grid_best[1])
            if grid_best[0] < 1e-12:
                pass

        found = None
        best_p = None
        best_rel = 1e99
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
            if rel < best_rel:
                best_rel = rel
                best_p = p[:]
            if rel < 1e-12:
                found = p
                break
        if best_p is None:
            rows.append(dict(k=k_ratio, ok=False))
            continue
        x4, x5 = best_p
        rel_err = best_rel

        # 该档 I_G：两侧故障各算一遍取大
        side_best = None
        for side in ("H", "M"):
            item = _side_inflow(side, x4, x5, x6, branches, x1, x2, x3,
                                ib_h, ib_m, target_h, target_m,
                                i1_h_ka, i1_m_ka, sf1, sf2)
            if side_best is None or item["ig"] > side_best["ig"]:
                side_best = item
        row = dict(k=k_ratio, ok=True, rel=rel_err, x4=x4, x5=x5, x6=x6,
                   side=side_best["side"], ig=side_best["ig"],
                   i_n_hv=side_best["i_n_hv"], i_n_mv=side_best["i_n_mv"],
                   i_z=side_best["i_z"], ik1=side_best["ik1"])
        rows.append(row)
        if best is None or row["ig"] > best["ig"]:
            best = row
    return {"k_rows": rows, "best": best, "z1_h": z1_h, "z1_m": z1_m}


def _side_inflow(side, x4, x5, x6, branches, x1, x2, x3,
                 ib_h, ib_m, target_h, target_m, i1_h_ka, i1_m_ka, sf1, sf2):
    y0 = zero_admittance(x4, x5, x6, branches)
    inv0 = _inverse(y0)
    fault = 0 if side == "H" else 1
    z0 = inv0[fault][fault]
    # 正序等值
    y1 = positive_admittance(x1, x2, x3, branches)
    inv1 = _inverse(y1)
    z1 = inv1[fault][fault]
    ik1_pu = 3.0 / (2.0 * z1 + z0)
    i0 = ik1_pu / 3.0
    # 节点电压（零序注入 i0 在 fault 节点）
    n = len(y0)
    j = [0.0] * n
    j[fault] = i0
    u = [sum(inv0[r][c] * j[c] for c in range(n)) for r in range(n)]

    sum_h = 0.0
    sum_m = 0.0
    for i, (x_h, x_m, x_l) in enumerate(branches):
        node = 2 + i
        sum_h += (u[0] - u[node]) / x_h
        sum_m += (u[1] - u[node]) / x_m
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




