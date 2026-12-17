# -*- coding: utf-8 -*-
"""接地设计内核测试：允许值 / 热稳定+腐蚀选型 / A.0.3 水平地网。

基准算例（主人 2026-12-16 给的）：
    I_G = 22.62526879253565 kA，有效接地，t_e = 1 s，设计年限 40 a
    变电站 150 m × 100 m，ρ = 100 Ω·m，K季 = 1，埋深 h = 0.8 m

手算：
    R_allow = 2000 / 22625.26879253565 = 0.0883967 Ω
    S_引 = 22625.2688/70 × 1 = 323.218 → 324 mm²
    S_网 = ceil(0.75 × 324) = 243 mm²
    ΔT = 0.065 × 40 = 2.6 mm
    60×6 → 60×3.4 = 204 < 243；60×8 → 60×5.4 = 324 ≥ 243 → 选 60×8
    地网：150/6=25 跨（s=6.0）→ 26 根；100/6→16 跨（s=6.25）→ 17 根
          L = 26×100 + 17×150 = 5150 m，L₀ = 500 m，S = 15000 m²
          d = 60/2 = 30 mm = 0.03 m
          B = 1/(1+4.6·0.8/√15000) = 0.970829
          α₁ = (3·ln(500/√15000) − 0.2)·√15000/500 = 0.984723
          R_e = 0.213·100/√15000·(1+B) + 100/(2π·5150)·(ln(15000/(9·0.8·0.03)) − 5B)
              = 0.359437 + 0.003110 ... → 见下方断言
          R_n = α₁·R_e = 0.356672 Ω
    比：0.356672 / 0.0883967 = 4.0349 倍 → 不合格
"""

import math

import pytest

from grounding import design


IG = 22.62526879253565   # kA


def test_allowed_effective():
    assert design.allowed_resistance(IG, "有效接地") == pytest.approx(0.08839674, rel=1e-6)
    assert design.allowed_resistance(IG) == pytest.approx(0.08839674, rel=1e-6)


def test_allowed_ineffective_is_4_ohm_for_now():
    assert design.allowed_resistance(IG, "非有效接地") == 4.0
    assert design.allowed_resistance(1.0, "非有效接地") == 4.0


def test_allowed_requires_positive_current():
    with pytest.raises(ValueError):
        design.allowed_resistance(0.0)


def test_min_sections_round_up_and_75_percent():
    s = design.min_sections(IG, 1.0)
    assert (s.lead_mm2, s.grid_mm2) == (324, 243)
    s = design.min_sections(IG, 0.5)
    assert (s.lead_mm2, s.grid_mm2) == (229, 172)
    s = design.min_sections(IG, 0.6)
    assert (s.lead_mm2, s.grid_mm2) == (251, 189)


def test_min_sections_invalid():
    with pytest.raises(ValueError):
        design.min_sections(IG, 0.0)
    with pytest.raises(ValueError):
        design.min_sections(0.0, 1.0)


def test_corrosion_loss():
    assert design.corrosion_loss(40) == pytest.approx(2.6)
    assert design.corrosion_loss(0) == 0.0
    assert design.corrosion_loss() == pytest.approx(design.CORROSION_RATE * 40)


def test_flat_bar_series_is_given_table():
    assert design.FLAT_BARS == (
        (50.0, 4.0), (50.0, 6.0), (60.0, 6.0), (60.0, 8.0),
        (80.0, 8.0), (80.0, 10.0), (100.0, 10.0), (125.0, 10.0),
    )


def test_select_flat_bar_243_picks_60x8():
    bar = design.select_flat_bar(243, 40)
    assert (bar.width_mm, bar.thick_mm) == (60.0, 8.0)
    assert bar.area_mm2 == 480.0
    assert bar.net_area_mm2 == pytest.approx(60.0 * (8.0 - 2.6))
    assert bar.equiv_diameter_m == pytest.approx(0.03)
    assert bar.label == "60×8"


def test_select_flat_bar_172_skips_50x6_by_a_hair():
    # 50×6 = 50×3.4 = 170 < 172，差 2 mm² 也要跳到 60×6
    assert design.select_flat_bar(172, 40).label == "60×6"
    # 170 正好的时候用 50×6
    assert design.select_flat_bar(170, 40).label == "50×6"


def test_select_flat_bar_none_big_enough_raises():
    with pytest.raises(ValueError):
        design.select_flat_bar(5000, 40)


def test_select_flat_bar_corrosion_eats_thickness():
    # 40 年损失 2.6mm 后 50×4 只剩 50×1.4 = 70
    bar = design.select_flat_bar(70, 40)
    assert bar.label == "50×4"


def test_grid_layout_150x100():
    g = design.grid_layout(150, 100)
    assert g.nx == 25 and g.sx_m == 6.0
    assert g.ny == 16 and g.sy_m == 6.25
    assert g.area_m2 == 15000
    assert g.perimeter_m == 500
    assert g.conductor_long == 17      # 沿长边方向（每条 150m）: ny+1
    assert g.conductor_short == 26     # 沿短边方向（每条 100m）: nx+1
    assert g.total_length_m == pytest.approx(17 * 150 + 26 * 100)
    assert g.total_length_m == 5150


def test_spacing_short_side_boundary_splits_in_two():
    # 11m：按 6m 分只有 1 跨 = 11m > 10 → 分两跨摊开（5.5m）
    assert design._spans(11.0) == (2, 5.5)
    assert design._spans(10.0) == (1, 10.0)
    assert design._spans(12.0) == (2, 6.0)
    assert design._spans(13.0) == (2, 6.5)


def test_resistance_a03_base_50mm():
    g = design.grid_layout(150, 100)
    r = design.resistance_a03(g, rho=100, h_m=0.8, width_mm=50, season=1.0)
    assert r.B == pytest.approx(0.9708294, rel=1e-6)
    assert r.alpha == pytest.approx(0.9847233, rel=1e-6)
    assert r.d_m == pytest.approx(0.025)
    assert r.R_e == pytest.approx(0.36276914, rel=1e-6)
    assert r.R_n == pytest.approx(0.35722722, rel=1e-6)


def test_resistance_a03_60mm_matches_hand_calc():
    g = design.grid_layout(150, 100)
    r = design.resistance_a03(g, rho=100, h_m=0.8, width_mm=60, season=1.0)
    # 手算 R_e：0.213·100/√15000·(1+0.970829) = 0.342750
    #           100/(2π·5150)·(ln(15000/(9·0.8·0.03)) − 5·0.970829)
    #         = 0.0030906·(11.3307 − 4.8541) = 0.020014
    re = 0.213 * 100 / math.sqrt(15000) * (1 + 0.9708294165) \
        + 100 / (2 * math.pi * 5150) * (math.log(15000 / (9 * 0.8 * 0.03)) - 5 * 0.9708294165)
    assert r.R_e == pytest.approx(re, rel=1e-9)
    assert r.R_n == pytest.approx(0.9847233 * re, rel=1e-6)
    assert r.R_n == pytest.approx(0.35667239, rel=1e-6)


def test_season_factor_scales_resistance_linearly():
    g = design.grid_layout(150, 100)
    a = design.resistance_a03(g, 100, 0.8, 60, season=1.0)
    b = design.resistance_a03(g, 100, 0.8, 60, season=1.2)
    assert b.rho_design == pytest.approx(120)
    assert b.R_n / a.R_n == pytest.approx(1.2, rel=1e-12)


def test_evaluate_horizontal_only_fails_against_2000_over_IG():
    res = design.evaluate(IG, "有效接地", 1.0, 40, 150, 100, 100, 1.0, 0.8, with_rods=False)
    assert res.vertical is None
    assert res.allowed_ohm == pytest.approx(0.08839674, rel=1e-6)
    assert res.sections.grid_mm2 == 243
    assert res.bar.label == "60×8"
    assert res.grid.R_n == pytest.approx(0.35667239, rel=1e-6)
    assert res.resistance_ohm == pytest.approx(0.35667239, rel=1e-6)
    assert res.passed is False
    assert res.ratio == pytest.approx(4.0349, rel=1e-4)


def test_evaluate_passes_in_low_resistivity_soil():
    # ρ=20 时 0.356672×0.2 = 0.07133 < 0.08840
    res = design.evaluate(IG, "有效接地", 1.0, 40, 150, 100, 20, 1.0, 0.8, with_rods=False)
    assert res.passed is True
    assert res.grid.R_n == pytest.approx(0.071334, rel=1e-5)


# ----------------------------- 垂直接地极 ---------------------------------- #
def test_vertical_rod_resistance_a01():
    # ρ=100, l=3, d=17.3mm: 100/(2π·3)·(ln(24/0.0173) − 1) = 33.078247
    assert design.vertical_rod_resistance(100, 3.0, 17.3) == pytest.approx(33.078247, rel=1e-6)


def test_vertical_electrodes_85_percent_at_every_node():
    g = design.grid_layout(150, 100)
    v = design.vertical_electrodes(g, 100.0, 0.35667239, fill=0.85,
                                   length_m=3.0, diameter_mm=17.3)
    assert v.nodes == 442                 # (25+1)·(16+1)
    assert v.count == 376                 # round(442×0.85) = 376
    assert v.R_rod == pytest.approx(33.078247, rel=1e-6)
    assert v.R_vertical == pytest.approx(33.078247 / 376, rel=1e-6)
    assert v.R_parallel == pytest.approx(0.070568, rel=1e-4)
    # η 查表 F.0.4：超过 6 根 → 0.65（主人 2026-12-16 纠正，不是 0.9）
    assert v.eta == 0.65
    assert v.R_total == pytest.approx(0.108567, rel=1e-4)
    assert v.spacing_ok is True           # 6.0 ≥ 2×3


def test_utilization_eta_table_f04():
    # 表 F.0.4「以水平接地极连接的垂直接地极」取每档较小值（D/l=2）
    assert design.utilization_eta(2) == 0.80
    assert design.utilization_eta(3) == 0.70
    assert design.utilization_eta(4) == 0.70
    assert design.utilization_eta(6) == 0.65
    # 超过 6 根 → 0.65
    assert design.utilization_eta(7) == 0.65
    assert design.utilization_eta(376) == 0.65


def test_vertical_spacing_rule_513_8_flags_short_side():
    # 11m 的边被摊成 5.5m 跨 → 小于 2×3m，校核应报 False
    g = design.grid_layout(11, 11)
    v = design.vertical_electrodes(g, 100.0, 0.5, fill=0.85, length_m=3.0)
    assert v.spacing_ok is False


def test_evaluate_with_rods_uses_065_eta_and_fails_at_rho_100():
    # η 不是 0.9 而是表 F.0.4 的 0.65 → 0.070568/0.65 = 0.108567 Ω
    # 0.108567 / 0.088397 = 1.228 倍 → 还是不合格
    res = design.evaluate(IG, "有效接地", 1.0, 40, 150, 100, 100, 1.0, 0.8)
    assert res.vertical is not None
    assert res.vertical.count == 376
    assert res.vertical.eta == 0.65
    assert res.resistance_ohm == pytest.approx(0.108567, rel=1e-4)
    assert res.passed is False
    assert res.ratio == pytest.approx(1.2282, rel=1e-3)


# ----------------------------- 方法二：深钻接地极 -------------------------- #
def test_deep_well_depth_rule():
    assert design.deep_well_depth(100) == 40.0     # min(40, (100-8)/2=46) → 40
    assert design.deep_well_depth(60) == 25.0      # (60-8)/2=26 → 25
    assert design.deep_well_depth(80) == 35.0      # (80-8)/2=36 → 35
    assert design.deep_well_depth(50) == 20.0      # (50-8)/2=21 → 20
    with pytest.raises(ValueError):
        design.deep_well_depth(12)                  # (12-8)/2=2 → 不够 5


def test_deep_well_layout_5_at_corners_plus_center():
    g = design.grid_layout(150, 100)
    pos = design.place_deep_wells(g, 40.0)
    assert len(pos) == 5
    assert pos[:4] == ((0.0, 0.0), (150.0, 0.0), (0.0, 100.0), (150.0, 100.0))
    assert pos[4] == (72.0, 50.0)
    for i in range(len(pos)):
        for j in range(i + 1, len(pos)):
            assert math.hypot(pos[i][0] - pos[j][0], pos[i][1] - pos[j][1]) >= 80.0 - 1e-9


def test_deep_well_resistance_a05():
    r = design.deep_well_resistance(100.0, 30.0, 10.0, 40.0, 0.05)
    assert r.rho_a == pytest.approx(36.36363636363637, rel=1e-12)
    assert r.C == pytest.approx(-0.159194942, rel=1e-6)
    assert r.R_well == pytest.approx(1.14471631, rel=1e-6)


def test_deep_well_resistance_upper_only():
    # l ≤ H 时 ρa = ρ1（电极没穿入下层）
    r = design.deep_well_resistance(100.0, 30.0, 50.0, 40.0, 0.05)
    assert r.rho_a == 100.0


def test_deep_well_system_end_to_end():
    g = design.grid_layout(150, 100)
    s = design.deep_well_system(g, 100.0, 30.0, 10.0, 0.10856652621783798)
    assert s.count == 5
    assert s.depth_m == 40.0
    assert s.eta == 0.65            # 5 口井 → 表 F.0.4 的 6 根档最小值
    assert s.R_well == pytest.approx(1.14471631, rel=1e-6)
    assert s.R_vertical == pytest.approx(0.22894326, rel=1e-6)
    assert s.R_parallel == pytest.approx(0.07364401, rel=1e-5)
    assert s.R_total == pytest.approx(0.11329848, rel=1e-5)


def test_deep_well_system_ratio_still_fails():
    g = design.grid_layout(150, 100)
    s = design.deep_well_system(g, 100.0, 30.0, 10.0, 0.10856652621783798)
    allowed = design.allowed_resistance(IG)
    assert s.R_total > allowed
    assert s.R_total / allowed == pytest.approx(1.2817, rel=1e-3)
def test_utilization_eta_single_well_is_one():
    # 表 F.0.4 从 2 根起；1 根没有相互屏蔽 → 1.0
    assert design.utilization_eta(1) == 1.0


def test_deep_well_options_sweep_1_to_5_and_pick_best():
    g = design.grid_layout(150, 100)
    rm = 0.10856652621783798
    opts = design.deep_well_options(g, 100.0, 30.0, 10.0, rm)
    assert [o.count for o in opts] == [1, 2, 3, 4, 5]
    assert [o.eta for o in opts] == [1.0, 0.80, 0.70, 0.70, 0.65]
    expect = [0.099162, 0.114071, 0.120741, 0.112439, 0.113298]
    for o, e in zip(opts, expect):
        assert o.R_total == pytest.approx(e, rel=1e-4)
    best = design.best_deep_well(g, 100.0, 30.0, 10.0, rm)
    assert best.count == 1
    assert best.eta == 1.0
    assert best.R_total == pytest.approx(0.099162, rel=1e-4)
    # 最好的也比允许值 0.088397 大 → 还是不合格
    assert best.R_total > design.allowed_resistance(IG)
    assert best.R_total / design.allowed_resistance(IG) == pytest.approx(1.1218, rel=1e-3)


def test_deep_well_count_subset_uses_first_n_positions():
    g = design.grid_layout(150, 100)
    s = design.deep_well_system(g, 100.0, 30.0, 10.0, 0.10856652621783798, count=2)
    assert s.count == 2
    assert s.positions == ((0.0, 0.0), (150.0, 0.0))
    assert s.eta == 0.80
    with pytest.raises(ValueError):
        design.deep_well_system(g, 100.0, 30.0, 10.0, 0.1, count=6)
# ----------------------------- 方法三：就近光伏地网 ----------------------- #
def test_nearby_grid_parallel_with_4_ohm():
    rm = 0.09916187284977929        # 方法一+二（1 口井）的结果
    r = design.nearby_grid_parallel(rm)
    assert r.conductors == 6
    assert r.R_near == 4.0
    assert r.R_total == pytest.approx(rm * 4.0 / (rm + 4.0), rel=1e-12)
    assert r.R_total == pytest.approx(0.096763, rel=1e-4)
    assert r.R_total / design.allowed_resistance(IG) == pytest.approx(1.0946, rel=1e-3)


def test_nearby_grid_r_near_is_input():
    a = design.nearby_grid_parallel(0.1, r_near=10.0)
    assert a.R_total == pytest.approx(0.1 * 10.0 / 10.1)
    with pytest.raises(ValueError):
        design.nearby_grid_parallel(0.1, r_near=0)
# ----------------------------- 方法五：物理降阻 ---------------------------- #
def test_physical_well_resistance_is_uniform_10():
    r = design.physical_well_resistance(40.0)
    # 10/(2π·40)·ln(4·40/0.05) = 0.321131
    assert r.rho_a == 10.0 and r.C == 0.0
    assert r.R_well == pytest.approx(0.32113115, rel=1e-6)
    assert design.PHYSICAL_RHO_OHM == 10.0


def test_physical_well_options_best_is_5_wells_and_passes():
    g = design.grid_layout(150, 100)
    rm = 0.10856652621783798
    opts = design.deep_well_options(g, 100.0, 30.0, 10.0, rm, physical=True)
    assert [o.count for o in opts] == [1, 2, 3, 4, 5]
    assert opts[0].R_total == pytest.approx(0.081136, rel=1e-4)
    assert opts[4].R_total == pytest.approx(0.062083, rel=1e-4)
    best = design.best_deep_well(g, 100.0, 30.0, 10.0, rm, physical=True)
    assert best.count == 5
    assert best.R_total <= design.allowed_resistance(IG)
    assert best.R_total / design.allowed_resistance(IG) == pytest.approx(0.7023, rel=1e-3)
    # physical 时井的两层参数被当成 10/10
    assert best.rho1 == 10.0 and best.rho2 == 10.0 and best.rho_a == 10.0
# ----------------------------- 离子接地极方案 ------------------------------- #
def test_ion_default_reduction_is_20_percent():
    assert design.ION_DEFAULT_REDUCTION == 0.20


def test_ion_replace_default_20pct_all_376_still_fails():
    # 降阻率只有 20% → 换到全换完也不够（0.0904），按规则「全换完就全换完」
    res = design.evaluate(IG, "有效接地", 1.0, 40, 150, 100, 100, 1.0, 0.8, ionic=True)
    plan = res.ion
    assert plan is not None
    assert plan.reduction == 0.20
    assert plan.total == 376
    assert plan.replaced == 376          # 全换完
    assert plan.R_ion == pytest.approx(33.078247 * 0.8, rel=1e-6)
    assert plan.R_total == pytest.approx(0.090432, rel=1e-4)
    assert plan.passed is False
    assert res.passed is False
    assert res.ratio == pytest.approx(1.0230, rel=1e-3)


def test_ion_replace_50pct_needs_107_rods():
    g = design.grid_layout(150, 100)
    allowed = design.allowed_resistance(IG)
    plan = design.ion_replace_until_pass(g, 100.0, 0.3566723882125305, allowed,
                                         reduction=0.50)
    assert plan.replaced == 107
    assert plan.R_total == pytest.approx(0.088390, rel=1e-4)
    assert plan.passed is True


def test_ion_replace_90pct_old_extreme_is_12():
    # 旧口径（ρ=10 → 降阻率 90%）只有 12 根 —— 只当厂家极限档
    g = design.grid_layout(150, 100)
    allowed = design.allowed_resistance(IG)
    plan = design.ion_replace_until_pass(g, 100.0, 0.3566723882125305, allowed,
                                         reduction=0.90)
    assert plan.replaced == 12
    assert plan.R_total == pytest.approx(0.088236, rel=1e-4)
    assert plan.passed is True


def test_ion_vertical_electrodes_helper_uses_reduction():
    g = design.grid_layout(150, 100)
    v = design.ion_vertical_electrodes(g, 100.0, 0.35667239)   # default 20%
    assert v.count == 376
    assert v.R_rod == pytest.approx(33.078247 * 0.8, rel=1e-6)
    v90 = design.ion_vertical_electrodes(g, 100.0, 0.35667239, reduction=0.90)
    assert v90.R_rod == pytest.approx(33.078247 * 0.1, rel=1e-6)

def test_allowed_resistance_gpr_limit_5000():
    assert design.GPR_LIMIT_DEFAULT_V == 2000.0
    assert design.GPR_LIMIT_RAISED_V == 5000.0
    assert design.allowed_resistance(IG, "有效接地", 5000.0) == pytest.approx(
        5000.0 / 22625.26879253565, rel=1e-12)
    assert design.allowed_resistance(IG, "有效接地", 5000.0) == pytest.approx(0.2210, rel=1e-3)
    # 非有效接地不受 5000 影响，还是 4Ω
    assert design.allowed_resistance(IG, "非有效接地", 5000.0) == 4.0


def test_low_voltage_backflash_433():
    assert design.LV_WITHSTAND_DEFAULT_V == 3000.0
    lv = design.low_voltage_backflash(2456.4, 3000.0)
    assert lv.required_v == pytest.approx(1.4 * 2456.4)
    assert lv.passed is False
    ok = design.low_voltage_backflash(2000.0, 3000.0)
    assert ok.required_v == pytest.approx(2800.0)
    assert ok.passed is True
    assert ok.ratio == pytest.approx(2800.0 / 3000.0)

def test_effective_gpr_cap_accounts_for_lv_withstand():
    # 不提高：2000
    assert design.effective_gpr_cap(2000.0, 3000.0) == pytest.approx(2000.0)
    # 放宽 5000 + 耐受 3000 → GPR 上限 = 3000/1.4 = 2142.857 V
    assert design.effective_gpr_cap(5000.0, 3000.0) == pytest.approx(3000.0 / 1.4)
    # 耐受 4000 → 4000/1.4 = 2857.14
    assert design.effective_gpr_cap(5000.0, 4000.0) == pytest.approx(4000.0 / 1.4)
    # 耐受非常大 → 回到 5000
    assert design.effective_gpr_cap(5000.0, 20000.0) == pytest.approx(5000.0)
    # 耐受小到 /1.4 < 2000 → 只能 2000
    assert design.effective_gpr_cap(5000.0, 2000.0) == pytest.approx(2000.0)

def test_deep_wells_until_stops_when_enough():
    g = design.grid_layout(150, 100)
    rm = 0.10856652621783798
    # 目标 0.1 Ω：1 口 0.099162 已够 → 停在 1 口
    s = design.deep_wells_until(g, 100.0, 30.0, 10.0, rm, 0.1)
    assert s.count == 1
    # 物理降阻、目标 0.07：1~3 口都不够，4 口 0.065933 才够 → 停 4 口
    s2 = design.deep_wells_until(g, 100.0, 30.0, 10.0, rm, 0.07, physical=True)
    assert s2.count == 4
    assert s2.R_total == pytest.approx(0.065933, rel=1e-4)
    # 目标 0.062（比 5 口的 0.062083 还小）→ 全打完仍不够 → 5 口
    s3 = design.deep_wells_until(g, 100.0, 30.0, 10.0, rm, 0.062, physical=True)
    assert s3.count == 5
    # 目标 0.088397（标准允许值）→ 物理降阻 1 口 0.081136 就够 → 停 1 口
    s4 = design.deep_wells_until(g, 100.0, 30.0, 10.0, rm, 0.088397, physical=True)
    assert s4.count == 1
    # 非物理、目标 0.09：1..5 口全 > 0.09 → 全打完 5 口
    s5 = design.deep_wells_until(g, 100.0, 30.0, 10.0, rm, 0.09)
    assert s5.count == 5
    with pytest.raises(ValueError):
        design.deep_wells_until(g, 100.0, 30.0, 10.0, rm, 0.0)

# ------------------------- 站房留边布置（2026-12-17 晚） -------------------------
def test_station_layout_74x538_as_owner_example():
    g = design.station_layout(74.0, 53.8)
    assert g.margin_x_m == pytest.approx(1.0)
    assert g.margin_y_m == pytest.approx(0.9)
    assert (g.length_m, g.width_m) == (72.0, 52.0)
    assert g.nx == 12 and g.spans_x == (6.0,) * 12
    assert g.ny == 8
    # 52 = 6×6 + 8×2：8 m 跨往边上（列表尾 = 右/上）放
    assert g.spans_y == (8.0,) + (6.0,) * 6 + (8.0,)
    assert sum(g.spans_y) == 52.0
    assert g.area_m2 == pytest.approx(3736.274334)
    assert g.perimeter_m == pytest.approx(242.849556)
    assert g.total_length_m == pytest.approx(1318.849556)
    assert g.corner_radius_m == 3.0
    assert g.conductor_long == 9 and g.conductor_short == 13
    assert g.sx_m == 6.0 and g.sy_m == 6.5
    assert g.station_length_m == 74.0 and g.station_width_m == 53.8


def test_wall_margin_integer_inner_and_take_largest():
    assert design.wall_margin(74.0) == (1.0, 72.0)      # 72/73 都行 → 取大留边
    assert design.wall_margin(53.8) == (0.9, 52.0)
    assert design.wall_margin(150.0) == (1.0, 148.0)
    assert design.wall_margin(100.0) == (1.0, 98.0)
    assert design.wall_margin(74.2) == (pytest.approx(0.6), 73.0)   # 74.2−2×0.6=73
    with pytest.raises(ValueError):
        design.wall_margin(53.8, 0.0, -1.0)


def test_integer_spans_6_to_9_and_symmetric_ends():
    assert design.integer_spans(72.0) == (6.0,) * 12
    assert design.integer_spans(73.0) == (6.0,) * 6 + (7.0,) + (6.0,) * 5
    assert design.integer_spans(52.0) == (8.0,) + (6.0,) * 6 + (8.0,)
    assert design.integer_spans(75.0) == (7.0,) + (6.0,) * 10 + (8.0,)
    assert design.integer_spans(77.0) == (8.0,) + (6.0,) * 10 + (9.0,)
    for inner in (60, 61, 62, 63, 64, 65, 66, 71, 74, 78, 79, 80, 148, 98):
        sp = design.integer_spans(float(inner))
        assert sum(sp) == inner
        assert all(float(s).is_integer() and 6 <= s <= 9 for s in sp), (inner, sp)


def test_station_layout_150x100_new_spans():
    g = design.station_layout(150.0, 100.0)
    assert (g.length_m, g.width_m) == (148.0, 98.0)
    assert g.nx == 24 and g.ny == 16
    assert g.spans_x == (8.0,) + (6.0,) * 22 + (8.0,)
    assert g.spans_y == (6.0,) * 8 + (8.0,) + (6.0,) * 7
    assert g.area_m2 == pytest.approx(14496.274334)
    assert g.perimeter_m == pytest.approx(486.849556)
    assert g.total_length_m == pytest.approx(4960.849556)
    assert g.corner_radius_m == 3.0

def test_station_layout_rounded_corners_nodes_and_rod_priority():
    g = design.station_layout(74.0, 53.8)
    assert g.corner_radius_m == 3.0
    nodes = design._grid_node_positions(g)
    assert len(nodes) == 13 * 9 - 4          # 倒角后 4 个角点不在网上
    assert (0.0, 0.0) not in nodes and (72.0, 0.0) not in nodes
    rods = design.vertical_electrode_positions(g)
    assert len(rods) == 96                    # round(113 × 0.85)
    edge = lambda p: min(p[0], 72 - p[0], p[1], 52 - p[1])
    boundary = [p for p in nodes if edge(p) == 0]
    assert boundary and all(p in rods for p in boundary)   # 边上优先，边上一个不落
    assert max(edge(p) for p in rods) <= min(edge(p) for p in nodes if p not in rods)
    # 打井的位置不放垂直接地极（仍然 96 根，挑后面的补）
    rods2 = design.vertical_electrode_positions(g, 0.85, avoid=[(6.0, 0.0)])
    assert (6.0, 0.0) not in rods2 and len(rods2) == 96
    # vertical_electrodes 的根数也按倒角后的交点数算
    gd = design.resistance_a03(g, 100.0, 0.8, 50.0, 1.0)
    v = design.vertical_electrodes(g, gd.rho_design, gd.R_n)
    assert v.nodes == 113 and v.count == 96


def test_deep_well_seeds_land_on_nearest_valid_nodes_after_rounding():
    g = design.station_layout(74.0, 53.8)
    pos = design.place_deep_wells(g, 20.0)
    nodes = set(design._grid_node_positions(g))
    # 四角倒掉后，前 4 个井位是离 4 个角最近的交点
    assert all(p in nodes for p in pos[:4])
    assert pos[0] == (0.0, 6.0) or pos[0] == (6.0, 0.0)