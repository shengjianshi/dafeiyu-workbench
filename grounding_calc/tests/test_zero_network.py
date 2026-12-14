# -*- coding: utf-8 -*-
"""零序网络：约束 X6/X3 = k 步进反推 X4/X5 + I_G。"""
import pytest

from grounding import TripleTransformer
from grounding.inflow import S_BASE_MVA, avg_voltage
from grounding.zero_network import (
    _inverse,
    positive_admittance,
    solve_zero_network,
    zero_admittance,
)


def _branches():
    # 单台星形支路（不换算，按 S_B/S_N）；两态各一条
    return [(0.009048, -0.000476, 0.017619), (0.009048, -0.000476, 0.017619)]


def test_zero_admittance_structure():
    y = zero_admittance(0.005, 0.01, 0.02, _branches())
    assert len(y) == 4        # H, M, N1, N2
    for i in range(4):
        for j in range(4):
            assert y[i][j] == pytest.approx(y[j][i], rel=1e-12)


def test_stepwise_solve_recovers_planted_zero_network():
    """构造 X4/X5/X6 → 正向算单相电流 → 按约束 k 反推还原 X4/X5。"""
    x1, x2, x3 = 0.00198, 0.00926, 0.00955
    br = _branches()
    x4, x5, x6 = 0.0030, 0.0040, 2.0 * x3
    inv1 = _inverse(positive_admittance(x1, x2, x3, br))
    inv0 = _inverse(zero_admittance(x4, x5, x6, br))
    ib_h = S_BASE_MVA / (3 ** 0.5 * avg_voltage(750.0))
    ib_m = S_BASE_MVA / (3 ** 0.5 * avg_voltage(330.0))
    i1_h = 3.0 / (2.0 * inv1[0][0] + inv0[0][0]) * ib_h
    i1_m = 3.0 / (2.0 * inv1[1][1] + inv0[1][1]) * ib_m

    res = solve_zero_network(43.001, i1_h, 51.961, i1_m, 44.576,
                             750.0, 330.0, 66.0, x1, x2, x3, br,
                             k_values=[2.0])
    row = res["k_rows"][0]
    assert row["ok"]
    assert row["rel"] < 1e-9
    assert row["x4"] == pytest.approx(x4, rel=1e-5)
    assert row["x5"] == pytest.approx(x5, rel=1e-5)
    assert row["x6"] == pytest.approx(x6, rel=1e-12)
    assert row["ig"] > 0


def test_custom_k_values_run():
    res = solve_zero_network(43.001, 40.014, 51.961, 59.524, 44.576,
                             750.0, 330.0, 66.0, 0.00198, 0.00926, 0.00955,
                             _branches(), k_values=[1.0, 2.0, 3.0])
    assert len(res["k_rows"]) == 3
    assert res["best"] is not None
