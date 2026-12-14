# -*- coding: utf-8 -*-
"""三绕组 4→4 反推测试：正算→反推往返、边界与不自洽报错。"""
import math

import pytest

from grounding.inflow import S_BASE_MVA, avg_voltage
from grounding.three_winding import (
    SystemImpedance,
    ThreeSolveError,
    TripleTransformer,
    forward_currents,
    inflow_currents,
    solve_system_impedance,
    star_branches,
)


def _trafo(count=2):
    return TripleTransformer(capacity_mva=180, uk_hm=14, uk_hl=23, uk_ml=8, count=count)


def test_star_branches():
    t = _trafo(count=2)
    x_h, x_m, x_l, x_t = star_branches(t, u_h_kv=220.0)
    k = S_BASE_MVA / 180.0 / 100.0 / 2.0 * (220.0 / 230.0) ** 2
    assert x_h == pytest.approx((14 + 23 - 8) / 2 * k, rel=1e-12)
    assert x_m == pytest.approx((14 + 8 - 23) / 2 * k, rel=1e-12)
    assert x_l == pytest.approx((23 + 8 - 14) / 2 * k, rel=1e-12)
    assert x_t == pytest.approx(x_h + x_m, rel=1e-12)
    assert x_t == pytest.approx(14 * S_BASE_MVA / 180.0 / 100.0 / 2.0
                                * (220.0 / 230.0) ** 2, rel=1e-12)


def test_roundtrip():
    """正算四个电流，再反推，应回到原系统阻抗。"""
    t = _trafo()
    x_h, x_m, x_l, x_t = star_branches(t, u_h_kv=220.0)
    true = SystemImpedance(0.012, 0.020, 0.030, 0.045, x_h, x_m, x_l, x_t, 0)
    i3h, i1h, i3m, i1m = forward_currents(true, 220.0, 110.0)

    res = solve_system_impedance(i3h, i1h, i3m, i1m, 220.0, 110.0, t)
    assert res.x1_h == pytest.approx(0.012, rel=1e-9)
    assert res.x0_h == pytest.approx(0.020, rel=1e-9)
    assert res.x1_m == pytest.approx(0.030, rel=1e-9)
    assert res.x0_m == pytest.approx(0.045, rel=1e-9)


def test_roundtrip_second_case():
    """换一组系统阻抗与电压等级（110/35），同样往返一致。"""
    t = TripleTransformer(capacity_mva=120, uk_hm=10.5, uk_hl=17.5, uk_ml=6.5, count=1)
    x_h, x_m, x_l, x_t = star_branches(t, u_h_kv=220.0)
    true = SystemImpedance(0.025, 0.060, 0.080, 0.120, x_h, x_m, x_l, x_t, 0)
    i3h, i1h, i3m, i1m = forward_currents(true, 110.0, 35.0)
    res = solve_system_impedance(i3h, i1h, i3m, i1m, 110.0, 35.0, t)
    assert res.x1_h == pytest.approx(0.025, rel=1e-8)
    assert res.x0_h == pytest.approx(0.060, rel=1e-8)
    assert res.x1_m == pytest.approx(0.080, rel=1e-8)
    assert res.x0_m == pytest.approx(0.120, rel=1e-8)


def test_rejects_non_positive_inputs():
    t = _trafo()
    with pytest.raises(ThreeSolveError):
        solve_system_impedance(0.0, 20.0, 25.0, 30.0, 220.0, 110.0, t)
    with pytest.raises(ThreeSolveError):
        solve_system_impedance(24.0, -1.0, 25.0, 30.0, 220.0, 110.0, t)


def test_inconsistent_data_raises():
    """两条母线数据互相矛盾（一个说系统很强、一个说系统很弱）→ 报错。"""
    t = _trafo()
    with pytest.raises(ThreeSolveError):
        solve_system_impedance(60.0, 5.0, 8.0, 200.0, 220.0, 110.0, t)


def test_bad_transformer_rejected():
    with pytest.raises(ValueError):
        TripleTransformer(capacity_mva=0, uk_hm=14, uk_hl=23, uk_ml=8)
    with pytest.raises(ValueError):
        TripleTransformer(capacity_mva=180, uk_hm=-14, uk_hl=23, uk_ml=8)


def _solved():
    t = _trafo()
    x_h, x_m, x_l, x_t = star_branches(t, u_h_kv=220.0)
    true = SystemImpedance(0.012, 0.020, 0.030, 0.045, x_h, x_m, x_l, x_t, 0)
    i3h, i1h, i3m, i1m = forward_currents(true, 220.0, 110.0)
    return solve_system_impedance(i3h, i1h, i3m, i1m, 220.0, 110.0, t), i1h, i1m


def test_inflow_chain_picks_larger_side():
    """遍历两侧故障，取 I_G 较大者；算例中中压侧故障占优。"""
    si, i1h, i1m = _solved()
    r = inflow_currents(si, 220.0, 110.0, i1h, i1m, 0.5, 0.9)
    assert r.fault_side == "M"
    assert r.i_z < r.ik1_ka
    assert r.ig_ground_ka == pytest.approx(
        max((r.ik1_ka - r.i_z) * 0.5, r.i_z * 0.9), rel=1e-12)


def test_inflow_zero_sequence_kcl():
    """零序网 KCL：故障侧绕组电流 = 低压支路 + 另一侧绕组。"""
    from grounding import three_winding as tw
    import math
    si, i1h, i1m = _solved()
    ib_h = S_BASE_MVA / (math.sqrt(3) * avg_voltage(220.0))
    ib_m = S_BASE_MVA / (math.sqrt(3) * avg_voltage(110.0))
    r = inflow_currents(si, 220.0, 110.0, i1h, i1m)
    i_h0 = r.i_n_hv / 3.0 / ib_h
    i_m0 = r.i_n_mv / 3.0 / ib_m
    z0 = tw._z0_mid(si.x0_m, si.x_h, si.x_m, si.x_l, si.x0_h)
    u_f = (r.ik1_ka / 3.0 / ib_m) * z0
    inner = tw._par(si.x_l, si.x_h + si.x0_h)
    u_n = u_f * inner / (si.x_m + inner)
    i_l0 = u_n / si.x_l
    assert i_m0 == pytest.approx(i_l0 + i_h0, rel=1e-9)


def test_inflow_rejects_zero_current():
    si, i1h, i1m = _solved()
    with pytest.raises(ValueError):
        inflow_currents(si, 220.0, 110.0, 0.0, i1m)


def test_no_mid_source_degrades_to_2x2():
    """中压侧无电源（草稿口径）：正序 M 支路断开，零序两侧保留。"""
    from grounding.three_winding import _z0_high, _z0_mid

    t = _trafo()
    x_h, x_m, x_l, x_t = star_branches(t, u_h_kv=220.0)
    ib_h = S_BASE_MVA / (math.sqrt(3) * avg_voltage(220.0))
    ib_m = S_BASE_MVA / (math.sqrt(3) * avg_voltage(110.0))
    x1h, x0h_t, x0m_t = 0.012, 0.020, 0.045
    x_t2 = x_h + x_m
    z0h = _z0_high(x0h_t, x_h, x_m, x_l, x0m_t)
    z0m = _z0_mid(x0m_t, x_h, x_m, x_l, x0h_t)
    i3h = ib_h / x1h
    i3m = ib_m / (x1h + x_t2)
    i1h = 3.0 / (2.0 * x1h + z0h) * ib_h
    i1m = 3.0 / (2.0 * (x1h + x_t2) + z0m) * ib_m

    si = solve_system_impedance(i3h, i1h, i3m, i1m, 220.0, 110.0, t, mid_source=False)
    assert si.x1_h == pytest.approx(x1h, rel=1e-9)
    assert si.x1_m > 1e8
    assert si.x0_h == pytest.approx(x0h_t, rel=1e-7)
    assert si.x0_m == pytest.approx(x0m_t, rel=1e-7)

    r = inflow_currents(si, 220.0, 110.0, i1h, i1m)
    assert 0 < r.i_n_mv <= r.ik1_ka * 1.000001





def test_sequence_voltages_sum_zero():
    """单相接地：短路点 A 相 U_A1 + U_A2 + U_A0 = 0。"""
    si, i1h, i1m = _solved()
    r = inflow_currents(si, 220.0, 110.0, i1h, i1m, 0.5, 0.9, u_l_kv=35.0)
    assert abs(r.ua_sum_kv) < 1e-6
    assert r.ua1_kv > 0 > r.ua2_kv
    assert r.ua0_kv < 0




def test_main_tap_overrides_base_voltage():
    """主分接电压：set_main_taps 后 avg_voltage 返回所选档。"""
    from grounding import set_main_taps
    from grounding.inflow import avg_voltage

    set_main_taps({330.0: 363.0, 110.0: 126.0})
    try:
        assert avg_voltage(330.0) == 363.0
        assert avg_voltage(110.0) == 126.0
        assert avg_voltage(35.0) == 37.0        # 未覆盖的仍用平均
    finally:
        set_main_taps({})
    assert avg_voltage(330.0) == 345.0
