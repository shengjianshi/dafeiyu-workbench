# -*- coding: utf-8 -*-
"""接触电位差 / 跨步电位差（4.2.2 + 附录 D）测试。

基准算例（主人 2026-12-16）：
    150×100 m，ρ=100，K季=1，h=0.8，d=0.03（60×8 扁钢 → b/2），
    L_c=5150，L_R=376×3=1128，L_r=3，I_G=22.6253 kA，t_s=1 s，
    ρ_s=200（人站的地方，先固定），C_s=1，有效接地。

手算：
    n = n_a·n_b·n_c·n_d = 20.6×1.0103×1×1 = 20.8113
    K_h = √1.8 = 1.34164
    K_m = 0.448119；K_i = 0.644+0.148n = 3.72407
    L_M = 5150 + [1.55+1.22×3/180.278]×1128 = 6921.30 m
    U_m = 100×22625.27×0.448119×3.72407/6921.30 = 545.53 V
    K_s = 0.296878；L_s = 0.75×5150+0.85×1128 = 4821.3 m
    U_s = 100×22625.27×0.296878×3.72407/4821.3 = 518.83 V
    U_t 允许 = (174+0.17×200)/1 = 208 V；U_s 允许 = (174+0.7×200)/1 = 314 V
"""

import math

import pytest

from grounding import design
from grounding import touch_step as ts


IG = 22.62526879253565
RHO = 100.0
L_R = 376 * 3.0


def _res(**kw):
    g = design.grid_layout(150, 100)
    args = dict(ig_ka=IG, rho=RHO, season=1.0, h_m=0.8, d_m=0.03,
                L_R=L_R, rod_length_m=3.0, t_s=1.0,
                rho_s=200.0, cs=1.0, grounding_type="有效接地")
    args.update(kw)
    return ts.touch_step_calc(g, **args)


def test_geometry_and_factors_match_hand_calc():
    r = _res()
    assert r.n == pytest.approx(20.81131, rel=1e-6)
    assert r.D_m == pytest.approx(6.125)
    assert r.K_h == pytest.approx(math.sqrt(1.8), rel=1e-12)
    assert r.K_m == pytest.approx(0.4481192, rel=1e-6)
    assert r.K_i == pytest.approx(0.644 + 0.148 * 20.81131, rel=1e-6)
    assert r.L_M == pytest.approx(6921.3007, rel=1e-6)
    assert r.K_s == pytest.approx(0.2968779, rel=1e-6)
    assert r.L_s == pytest.approx(4821.3)


def test_potentials_match_hand_calc():
    r = _res()
    assert r.U_m == pytest.approx(545.529, rel=1e-5)
    assert r.U_s == pytest.approx(518.831, rel=1e-5)
    assert r.U_t_allow == pytest.approx(208.0)
    assert r.U_s_allow == pytest.approx(314.0)
    assert r.touch_passed is False
    assert r.step_passed is False
    assert r.passed is False
    assert r.touch_ratio == pytest.approx(2.6227, rel=1e-3)
    assert r.step_ratio == pytest.approx(1.6523, rel=1e-3)


def test_allowable_effective_formula():
    a = ts.allowable_touch_step("有效接地", 200.0, 1.0, 1.0)
    assert (a.U_t, a.U_s) == pytest.approx((208.0, 314.0))
    assert a.formula == "4.2.2-1/-2"
    # t_s=0.5 → ÷√0.5
    b = ts.allowable_touch_step("有效接地", 200.0, 1.0, 0.5)
    assert b.U_t == pytest.approx((174 + 0.17 * 200) / math.sqrt(0.5))
    assert b.U_s == pytest.approx((174 + 0.7 * 200) / math.sqrt(0.5))


def test_allowable_ineffective_formula():
    a = ts.allowable_touch_step("非有效接地", 200.0, 1.0, 1.0)
    assert a.U_t == pytest.approx(50 + 0.05 * 200)     # 60 V
    assert a.U_s == pytest.approx(50 + 0.2 * 200)      # 90 V
    assert a.formula == "4.2.2-3/-4"


def test_season_factor_scales_potentials():
    a = _res()
    b = _res(season=1.2)
    assert b.rho_design == pytest.approx(120.0)
    assert b.U_m == pytest.approx(a.U_m * 1.2, rel=1e-12)
    assert b.U_s == pytest.approx(a.U_s * 1.2, rel=1e-12)
    # 允许值里的 ρ_s 是固定的 200，不跟季节走
    assert b.U_t_allow == pytest.approx(a.U_t_allow)
    assert b.U_s_allow == pytest.approx(a.U_s_allow)


def test_no_vertical_rods_uses_lc_only():
    r = _res(L_R=0.0)
    assert r.L_M == pytest.approx(5150.0)
    assert r.L_s == pytest.approx(0.75 * 5150.0)
    # 没有垂直接地极时 L_M=L_c → U_m 更大
    assert r.U_m > _res().U_m


def test_rho_s_default_is_200():
    assert ts.DEFAULT_SURFACE_RHO == 200.0
    assert ts.DEFAULT_CS == 1.0
    assert ts.SURFACE_METHODS == ("铺碎石", "铺沥青", "铺绝缘水泥")

def test_insulated_surface_5000_passes():
    r = _res(rho_s=ts.SURFACE_RHO_INSULATED)
    assert ts.SURFACE_RHO_INSULATED == 5000.0
    assert r.U_t_allow == pytest.approx(1024.0)     # 174 + 0.17×5000
    assert r.U_s_allow == pytest.approx(3674.0)     # 174 + 0.7×5000
    assert r.passed is True
    assert r.touch_ratio == pytest.approx(0.5327, rel=1e-3)
    assert r.step_ratio == pytest.approx(0.1412, rel=1e-3)


def test_insulation_hint_exists():
    assert "绝缘" in ts.INSULATION_HINT

def test_surface_attenuation_cs_5000_100mm():
    cs = ts.surface_attenuation(100.0, 5000.0, 0.1)
    assert cs == pytest.approx(0.67849, rel=1e-4)
    assert ts.surface_attenuation(100.0, 100.0, 0.1) == pytest.approx(1.0)
    assert ts.SURFACE_THICKNESS == 0.1
    assert ts.FOOT_DISC_RADIUS == 0.08


def test_insulated_5000_with_100mm_layer_uses_cs_from_appendix_c():
    r = _res(rho_s=5000.0, h_s=ts.SURFACE_THICKNESS, cs=None)
    assert r.cs == pytest.approx(0.67849, rel=1e-4)
    assert r.h_s == 0.1
    assert r.U_t_allow == pytest.approx(750.72, rel=1e-4)
    assert r.U_s_allow == pytest.approx(2548.72, rel=1e-4)
    assert r.passed is True
    assert r.touch_ratio == pytest.approx(0.7267, rel=1e-3)


def test_cs_none_without_hs_falls_back_to_one():
    r = _res(rho_s=5000.0, cs=None)
    assert r.cs == 1.0
    assert r.U_t_allow == pytest.approx(1024.0)

def test_deep_well_length_is_also_a_vertical_electrode():
    g = design.grid_layout(74, 53)
    kw = dict(ig_ka=4.11, rho=450.0, season=1.5, h_m=2.2, d_m=0.025,
              L_R=99 * 3.0, rod_length_m=3.0, t_s=1.0, rho_s=200.0, cs=1.0,
              grounding_type="有效接地")
    base = ts.touch_step_calc(g, **kw)
    deep = ts.touch_step_calc(g, **kw, L_R_deep=3 * 20.0, deep_length_m=20.0)
    diag = math.hypot(74.0, 53.0)
    # L_M / L_s 里都要把 3 口 × 20 m = 60 m 的井身加进去（按 20 m 单独套系数）
    assert deep.L_M == pytest.approx(base.L_M + (1.55 + 1.22 * 20.0 / diag) * 60.0)
    assert deep.L_s == pytest.approx(base.L_s + 0.85 * 60.0)
    assert deep.U_m == pytest.approx(base.U_m * base.L_M / deep.L_M)
    assert deep.U_s == pytest.approx(base.U_s * base.L_s / deep.L_s)
    assert deep.U_m < base.U_m and deep.U_s < base.U_s
    # 不给 deep_length_m → 用 rod_length_m 套系数
    d2 = ts.touch_step_calc(g, **kw, L_R_deep=60.0)
    assert d2.L_M == pytest.approx(base.L_M + (1.55 + 1.22 * 3.0 / diag) * 60.0)


def test_surface_thickness_choices_02_03():
    assert ts.surface_attenuation(675.0, 5000.0, 0.2) == pytest.approx(0.8581, rel=1e-3)
    assert ts.surface_attenuation(675.0, 5000.0, 0.3) == pytest.approx(0.9045, rel=1e-3)

def test_local_dense_touch_estimate_swaps_only_km():
    r = _res()
    km, um = ts.local_dense_touch_estimate(r, 0.03)
    assert km == pytest.approx(0.17794, rel=1e-3)
    assert um == pytest.approx(r.U_m * km / r.K_m)
    assert um == pytest.approx(216.62, rel=1e-3)
    assert um > r.U_t_allow          # 150×100 基准算例：粗估后仍 208 V 不够
    with pytest.raises(ValueError):
        ts.local_dense_touch_estimate(r, 0.0)