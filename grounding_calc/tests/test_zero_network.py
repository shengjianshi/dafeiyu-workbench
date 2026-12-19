# -*- coding: utf-8 -*-
"""零序网络：X5 步进，每档解 X4/X6，汇总取最大 I_G。"""
import pytest

from grounding.inflow import S_BASE_MVA, avg_voltage
from grounding.zero_network import (
    _inverse,
    positive_admittance,
    solve_zero_network,
    zero_admittance,
)


def _branches():
    return [(0.009048, -0.000476, 0.017619), (0.009048, -0.000476, 0.017619)]


def test_zero_admittance_structure():
    y = zero_admittance(0.005, 0.01, 0.02, _branches())
    assert len(y) == 4        # H, M, N1, N2
    for i in range(4):
        for j in range(4):
            assert y[i][j] == pytest.approx(y[j][i], rel=1e-12)


def test_x5_step_recovers_planted_x4_x6():
    """给定 X5，构造 X4/X6 → 正向算单相电流 → 反推应还原 X4/X6。"""
    x1, x2, x3 = 0.00198, 0.00926, 0.00955
    br = _branches()
    x4, x5, x6 = 0.0030, 0.0040, 0.0050
    inv1 = _inverse(positive_admittance(x1, x2, x3, br))
    inv0 = _inverse(zero_admittance(x4, x5, x6, br))
    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(750.0))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(330.0))
    i1_h = 3.0 / (2.0 * inv1[0][0] + inv0[0][0]) * ib_h
    i1_m = 3.0 / (2.0 * inv1[1][1] + inv0[1][1]) * ib_m

    res = solve_zero_network(43.001, i1_h, 51.961, i1_m, 44.576,
                             750.0, 330.0, 66.0, x1, x2, x3, br,
                             x5_values=[x5])
    row = res["x5_rows"][0]
    assert row["ok"]
    assert row["rel"] < 1e-9
    assert row["x4"] == pytest.approx(x4, rel=1e-5)
    assert row["x5"] == pytest.approx(x5)
    assert row["x6"] == pytest.approx(x6, rel=1e-5)
    assert row["ig"] > 0


def test_x5_step_multiple_and_max_ig():
    res = solve_zero_network(43.001, 40.014, 51.961, 59.524, 44.576,
                             750.0, 330.0, 66.0, 0.00198, 0.00926, 0.00955,
                             _branches(), x5_values=[1e-4, 1e-3, 1e-2])
    assert len(res["x5_rows"]) == 3
    assert res["best"] is not None
    ok_rows = [r for r in res["x5_rows"] if r["ok"]]
    assert ok_rows
    assert res["best"]["ig"] == max(r["ig"] for r in ok_rows)


def test_zero_admittance_with_zero_xm_branch():
    from grounding import TripleTransformer
    from grounding.pns_network import trafo_branches
    t = TripleTransformer(capacity_mva=240, uk_hm=14.0, uk_hl=35.0, uk_ml=21.0, count=4)
    br = trafo_branches(t, 220.0)
    y = zero_admittance(0.005, 0.01, 0.02, br)
    assert len(y) == 2                       # X_M=0 → N 与 M 合并
    res = solve_zero_network(50.0, 50.0, 24.32, 27.02, 43.5, 220.0, 110.0, 10.0,
                             0.00496, 0.02, 0.01, br, x5_values=[0.01, 0.1])
    assert len(res['x5_rows']) == 2          # 不崩
