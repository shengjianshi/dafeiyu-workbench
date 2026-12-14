# -*- coding: utf-8 -*-
"""正序四节点网络：三侧三相短路电流反推 X1/X2/X3。"""
import math

import pytest

from grounding import TripleTransformer
from grounding.inflow import S_BASE_MVA, avg_voltage
from grounding.pns_network import (
    PositiveSolveError,
    admittance_matrix,
    short_current,
    solve_positive,
    theoretical_currents,
)
from grounding.three_winding import star_branches


def _trafo():
    return TripleTransformer(capacity_mva=180, uk_hm=14.0, uk_hl=23.0, uk_ml=8.0, count=1)


def test_admittance_matrix_is_symmetric():
    y = admittance_matrix(0.012, 0.035, 0.020, 0.06, -0.002, 0.04)
    for i in range(4):
        for j in range(4):
            assert y[i][j] == pytest.approx(y[j][i], rel=1e-12)


def test_short_current_single_source_is_one_over_x1():
    # 没有变压器支路时，H 故障电流应 = 1/X1
    x_h = x_m = x_l = 1e6
    i_h = short_current(0, 0.012, 1e6, 0.02, x_h, x_m, x_l)
    assert i_h == pytest.approx(1.0 / 0.012, rel=1e-3)


def test_positive_roundtrip():
    t = _trafo()
    x_h, x_m, x_l, _ = star_branches(t, u_h_kv=330.0)
    x1, x2, x3 = 0.012, 0.035, 0.020
    i_h, i_m, i_l = theoretical_currents(x1, x2, x3, x_h, x_m, x_l)

    ib_h = S_BASE_MVA / (math.sqrt(3) * avg_voltage(330.0))
    ib_m = S_BASE_MVA / (math.sqrt(3) * avg_voltage(110.0))
    ib_l = S_BASE_MVA / (math.sqrt(3) * avg_voltage(35.0))
    res = solve_positive(i_h * ib_h, i_m * ib_m, i_l * ib_l, 330.0, 110.0, 35.0, t)
    assert res["x1"] == pytest.approx(x1, rel=1e-6)
    assert res["x2"] == pytest.approx(x2, rel=1e-6)
    assert res["x3"] == pytest.approx(x3, rel=1e-6)
    assert res["norm"] < 1e-12


def test_positive_rejects_bad_data():
    t = _trafo()
    with pytest.raises(PositiveSolveError):
        solve_positive(-1.0, 10.0, 10.0, 330.0, 110.0, 35.0, t)
