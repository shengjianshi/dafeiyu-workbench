# -*- coding: utf-8 -*-
"""正序网络（单台/多台；低压侧彼此不连）：三侧三相短路电流反推 X1/X2/X3。"""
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
    trafo_branches,
    unit_branches,
)


def _trafo(count=1):
    return TripleTransformer(capacity_mva=180, uk_hm=14.0, uk_hl=23.0, uk_ml=8.0, count=count)


def test_admittance_matrix_is_symmetric():
    branches = unit_branches(_trafo())
    y = admittance_matrix(0.012, 0.035, 0.020, branches)
    assert len(y) == 4
    for i in range(len(y)):
        for j in range(len(y)):
            assert y[i][j] == pytest.approx(y[j][i], rel=1e-12)


def test_short_current_single_source_is_one_over_x1():
    branches = [(1e6, 1e6, 1e6)]
    i_h = short_current(0, 0.012, 1e6, 0.02, branches)
    assert i_h == pytest.approx(1.0 / 0.012, rel=1e-3)


def test_positive_roundtrip_single():
    t = _trafo()
    branches = trafo_branches(t, u_h_kv=330.0)
    x1, x2, x3 = 0.012, 0.035, 0.020
    i_h, i_m, i_l = theoretical_currents(x1, x2, x3, branches)

    ib_h = S_BASE_MVA / (math.sqrt(3) * avg_voltage(330.0))
    ib_m = S_BASE_MVA / (math.sqrt(3) * avg_voltage(110.0))
    ib_l = S_BASE_MVA / (math.sqrt(3) * avg_voltage(35.0))
    res = solve_positive(i_h * ib_h, i_m * ib_m, i_l * ib_l, 330.0, 110.0, 35.0, t)
    assert res["x1"] == pytest.approx(x1, rel=1e-6)
    assert res["x2"] == pytest.approx(x2, rel=1e-6)
    assert res["x3"] == pytest.approx(x3, rel=1e-6)
    assert res["norm"] < 1e-12


def test_multi_trafo_matrix_and_roundtrip():
    t = _trafo(count=3)
    branches = trafo_branches(t, u_h_kv=330.0)
    assert len(branches) == 3
    y = admittance_matrix(0.012, 0.035, 0.020, branches)
    assert len(y) == 8          # H、M + 3×(N, L)
    for i in range(8):
        for j in range(8):
            assert y[i][j] == pytest.approx(y[j][i], rel=1e-12)

    x1, x2, x3 = 0.012, 0.035, 0.020
    i_h, i_m, i_l = theoretical_currents(x1, x2, x3, branches)
    ib_h = S_BASE_MVA / (math.sqrt(3) * avg_voltage(330.0))
    ib_m = S_BASE_MVA / (math.sqrt(3) * avg_voltage(110.0))
    ib_l = S_BASE_MVA / (math.sqrt(3) * avg_voltage(35.0))
    res = solve_positive(i_h * ib_h, i_m * ib_m, i_l * ib_l, 330.0, 110.0, 35.0, t)
    assert res["x1"] == pytest.approx(x1, rel=1e-6)
    assert res["x2"] == pytest.approx(x2, rel=1e-6)
    assert res["x3"] == pytest.approx(x3, rel=1e-6)
    assert res["norm"] < 1e-12


def test_multi_low_side_not_tied_together():
    """低压侧彼此独立：各台 L_i 都是自己的节点，同型下三台 L 故障电流相等。"""
    t3 = _trafo(count=3)
    br3 = trafo_branches(t3, u_h_kv=330.0)
    br1 = br3[:1]
    x1, x2, x3 = 0.012, 0.035, 0.020
    i_h3, i_m3, i_l3 = theoretical_currents(x1, x2, x3, br3)
    i_h1, i_m1, i_l1 = theoretical_currents(x1, x2, x3, br1)
    # H 侧：多台并联，电流大于单台
    assert i_h3 > i_h1 * 1.05
    # L 侧：三台各自独立，L_1 电流与单台时接近（略大是因为 H/M 母线被多台加强）
    assert i_l3 > i_l1 * 0.99
    # 各台的 L_i 电流彼此相等（同型对称，且 L_i 不互连）
    for node in (3, 5, 7):
        assert short_current(node, x1, x2, x3, br3) == pytest.approx(i_l3, rel=1e-9)


def test_positive_rejects_bad_data():
    t = _trafo()
    with pytest.raises(PositiveSolveError):
        solve_positive(-1.0, 10.0, 10.0, 330.0, 110.0, 35.0, t)


def test_zero_xm_branch_merges_nodes_without_crashing():
    """星形 X_M=0（Uk 14/35/21 这类）按节点合并，不再 1/0。"""
    t = TripleTransformer(capacity_mva=240, uk_hm=14.0, uk_hl=35.0, uk_ml=21.0, count=4)
    br = trafo_branches(t, 220.0)
    assert br[0][1] == pytest.approx(0.0, abs=1e-15)
    y = admittance_matrix(0.00496, 0.02, 0.01, br)
    assert len(y) == 6                       # H、M（4 台 N 并入）、4 个 L
    for i in range(len(y)):
        for j in range(len(y)):
            assert y[i][j] == pytest.approx(y[j][i], rel=1e-12)
    cur = theoretical_currents(0.00496, 0.02, 0.01, br)
    assert cur[0] == pytest.approx(255.861269, rel=1e-6)
    assert cur[1] == pytest.approx(174.661773, rel=1e-6)
    assert cur[2] == pytest.approx(10.726696, rel=1e-6)
