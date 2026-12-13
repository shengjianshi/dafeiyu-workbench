# -*- coding: utf-8 -*-
"""入地电流 I_n 内核测试。

算例基准：220 kV、2×180 MVA、Uk=14%、YNd11 双绕组，
I_k3 = 40 kA、I_k1 = 45 kA。手算：

    U_ph = 220/√3 = 127.017 kV
    Z1   = 127.017/40 = 3.17543 Ω
    Z0/Z1 = 3·40/45 − 2 = 0.666667
    Z0   = 2.11695 Ω
    X_T  = 0.14·220²/180 = 37.6444 Ω（单台），两台并联 Z_T0 = 18.8222 Ω
    I_n  = 45 · 2.11695/18.8222 = 5.0612 kA
"""

import pytest

from grounding.inflow import Transformer, compute, explain, ground_current


def _kv220():
    return dict(voltage_kv=220.0, ik3_ka=40.0, ik1_ka=45.0)


def test_two_unit_220kv():
    res = compute(transformers=[Transformer(capacity_mva=180, uk_percent=14, count=2)], **_kv220())

    assert res.u_ph_kv == pytest.approx(127.017, rel=1e-5)
    assert res.z1_ohm == pytest.approx(3.31976, rel=1e-4)
    assert res.z0_z1 == pytest.approx(2.0 / 3.0, rel=1e-9)
    assert res.z0_ohm == pytest.approx(2.21318, rel=1e-4)
    assert res.zt0_ohm == pytest.approx(18.8222, rel=1e-5)
    assert res.in_ka == pytest.approx(5.2912, rel=1e-4)
    assert res.residual_ka == pytest.approx(39.7088, rel=1e-4)
    assert res.ratio == pytest.approx(0.117583, rel=1e-4)
    assert res.zs0_ohm == pytest.approx(2.50808, rel=1e-3)
    assert res.i0_ka == pytest.approx(15.0, rel=1e-12)
    assert res.effective_grounding is True


def test_single_unit_zt_matches_formula():
    res = compute(
        transformers=[Transformer(capacity_mva=180, uk_percent=14, count=1)],
        voltage_kv=220.0,
        ik3_ka=40.0,
        ik1_ka=45.0,
    )
    assert res.zt0_ohm == pytest.approx(37.6444, rel=1e-5)
    assert res.in_ka == pytest.approx(2.6456, rel=1e-4)


def test_more_units_scale_in_with_unit_count():
    """台数只改 X_T = X_T1/N，I_n 按两倍关系增长但不超过 I_k1。"""
    r1 = compute(220.0, 40.0, 45.0, [Transformer(capacity_mva=180, uk_percent=14, count=1)])
    r2 = compute(220.0, 40.0, 45.0, [Transformer(capacity_mva=180, uk_percent=14, count=2)])
    r4 = compute(220.0, 40.0, 45.0, [Transformer(capacity_mva=180, uk_percent=14, count=4)])

    assert r2.in_ka > r1.in_ka
    assert r2.in_ka == pytest.approx(2.0 * r1.in_ka, rel=1e-3)
    assert r4.in_ka == pytest.approx(2.0 * r2.in_ka, rel=1e-3)
    assert r4.in_ka < 45.0                     # 不超 I_k1


def test_no_neutral_path_gives_zero():
    res = compute(transformers=[Transformer(capacity_mva=180, uk_percent=14, wiring="Yd11")], **_kv220())

    assert res.zt0_ohm is None
    assert res.in_ka == 0.0
    assert res.residual_ka == pytest.approx(45.0)
    assert any("I_n = 0" in w for w in res.warnings)


def test_terminal_station_consistency():
    """终端站自洽：Z0 接近单台 Z_T 时 I_n 接近 I_k1，入地电流≈0。"""
    zt1 = 0.14 * 220.0 * 220.0 / 180.0  # 37.6444 Ω（单台）
    z1 = (220.0 / 3 ** 0.5) / 40.0
    ik1 = 9.0  # 取使 Z0 略小于单台 Z_T 的值

    res = compute(
        220.0, 40.0, ik1,
        [Transformer(capacity_mva=180, uk_percent=14, count=1)],
        layout="terminal",
    )
    assert res.z0_ohm < zt1
    assert res.in_ka / ik1 > 0.95
    assert res.residual_ka < 0.05 * ik1
    assert not any("终端站" in w for w in res.warnings)


def test_contradiction_raises():
    """单相电流偏小 → 反推 Z0 大于单台 Z_T，模型不成立，必须报错。"""
    with pytest.raises(ValueError) as exc:
        compute(220.0, 40.0, 8.0, [Transformer(capacity_mva=180, uk_percent=14, count=1)])
    msg = str(exc.value)
    assert "X_T" in msg and "矛盾" in msg


def test_zero_sequence_ratio_non_positive_raises():
    with pytest.raises(ValueError) as exc:
        compute(220.0, 40.0, 61.0, [Transformer(capacity_mva=180, uk_percent=14)])
    assert "零序并联总" in str(exc.value)


def test_neutral_resistor_adds_three_r():
    base = compute(transformers=[Transformer(capacity_mva=180, uk_percent=14, count=2)], **_kv220())
    res = compute(
        transformers=[Transformer(capacity_mva=180, uk_percent=14, count=2, neutral_resistor_ohm=1.0)],
        **_kv220()
    )
    # 两台并联：单台 (X_T + 3R) / 2 = X_T/2 + 1.5R
    assert res.zt0_ohm == pytest.approx(base.zt0_ohm + 1.5, rel=1e-12)
    assert res.in_ka < base.in_ka


def test_manual_zero_ohm_override():
    res = compute(
        220.0, 40.0, 45.0,
        [Transformer(capacity_mva=180, uk_percent=14, zero_ohm=10.0)],
    )
    assert res.zt0_ohm == pytest.approx(10.0)
    assert res.in_ka == pytest.approx(9.9593, rel=1e-3)


def test_explain_mentions_numbers():
    res = compute(transformers=[Transformer(capacity_mva=180, uk_percent=14, count=2)], **_kv220())
    text = explain(res)
    assert "I_n = I_k1·Z_s0/(Z_s0 + Z_T)" in text
    assert "3.3198" in text
    assert "S_f1" in text


def test_negative_inputs_rejected():
    with pytest.raises(ValueError):
        compute(0.0, 40.0, 45.0, [Transformer(capacity_mva=180, uk_percent=14)])
    with pytest.raises(ValueError):
        compute(220.0, -40.0, 45.0, [Transformer(capacity_mva=180, uk_percent=14)])
    with pytest.raises(ValueError):
        compute(220.0, 40.0, 0.0, [Transformer(capacity_mva=180, uk_percent=14)])


def test_bad_wiring_rejected():
    with pytest.raises(ValueError):
        Transformer(capacity_mva=180, uk_percent=14, wiring="Ynz0")


def test_three_winding_wirings_conduct():
    """三绕组 / 自耦的四种写法都应有零序通路（界面按主人给的写法给选项）。"""
    for wiring in ("YNy0d11", "YNin0d11", "YNyn0d11", "YNa0d11"):
        t = Transformer(capacity_mva=180, uk_percent=14, wiring=wiring)
        assert t.provides_zero_sequence, wiring
        res = compute(220.0, 40.0, 45.0, [t])
        assert res.in_ka > 0.0, wiring


def test_ratio_above_three_warns_non_effective():
    # I_k1 = 20 kA, I_k3 = 40 kA → Z0/Z1 = 4 > 3
    res = compute(220.0, 40.0, 20.0, [Transformer(capacity_mva=180, uk_percent=14, count=2)])
    assert res.effective_grounding is False
    assert any("4.2.1-2" in w for w in res.warnings)


def test_per_unit_system_impedances():
    """教材口径：S_B=100MVA、U_B=平均额定电压；X_T* 带 (U_N/U_B)²。"""
    res = compute(110.0, 40.0, 45.0,
                  [Transformer(capacity_mva=180, uk_percent=14, count=2)])
    assert res.u_base_kv == 115.0
    assert res.z_base_ohm == pytest.approx(132.25, rel=1e-12)
    assert res.i_base_ka == pytest.approx(0.502041, rel=1e-5)
    assert res.x1_pu == pytest.approx(0.012551, rel=1e-4)
    assert res.x0_pu == pytest.approx(0.0083674, rel=1e-4)
    assert res.xt0_pu == pytest.approx(0.035578, rel=1e-4)
    assert res.xs0_pu == pytest.approx(0.010940, rel=1e-3)
    # 标幺分流式与有名值同基准，结果一致
    assert res.in_pu_ka == pytest.approx(10.5825, rel=1e-4)
    assert res.in_ka == pytest.approx(10.5825, rel=1e-4)
    assert res.in_pu_ka == pytest.approx(res.in_ka, rel=1e-3)


def test_avg_voltage_table():
    from grounding.inflow import avg_voltage
    assert avg_voltage(110.0) == 115.0
    assert avg_voltage(220.0) == 230.0
    assert avg_voltage(35.0) == 37.0
    assert avg_voltage(10.0) == 10.5
    assert avg_voltage(999.0) == 999.0






def test_ground_current_defaults():
    """默认 S_f1=0.9、S_f2=0.5：站内占优，I_G = D_f·I_g。"""
    res = compute(110.0, 25.0, 20.0, [Transformer(capacity_mva=50, uk_percent=8.5, count=2)])
    g = ground_current(res, 0.9, 0.5)
    assert g.ig_station == pytest.approx((20.0 - res.in_ka) * 0.9, rel=1e-9)
    assert g.ig_outside == pytest.approx(res.in_ka * 0.5, rel=1e-9)
    assert g.ig_ka == pytest.approx(max(g.ig_station, g.ig_outside), rel=1e-12)
    assert g.ig_ground_ka == pytest.approx(g.ig_ka, rel=1e-12)
    assert g.mode == "站内"


def test_ground_current_outside_mode():
    """站外系数大时取站外故障，I_g = I_n·S_f2。"""
    res = compute(110.0, 25.0, 20.0, [Transformer(capacity_mva=50, uk_percent=8.5, count=2)])
    g = ground_current(res, 0.1, 1.0)
    assert g.mode == "站外"
    assert g.ig_ka == pytest.approx(res.in_ka, rel=1e-12)


def test_ground_current_rejects_bad_coeff():
    res = compute(110.0, 25.0, 20.0, [Transformer(capacity_mva=50, uk_percent=8.5, count=2)])
    with pytest.raises(ValueError):
        ground_current(res, 1.5, 0.5)
    with pytest.raises(ValueError):
        ground_current(res, 0.9, -0.1)
