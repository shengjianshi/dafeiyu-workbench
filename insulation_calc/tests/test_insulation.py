# -*- coding: utf-8 -*-
"""insulation 计算内核自测：`python -m pytest -q`"""

from __future__ import annotations

import pytest

from insulation import check, compute, correct_kv, supported_voltages, um_of
from insulation import tables as T


# ---------------------------------------------------------------------------
# 电压 → Um
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("voltage,expected", [
    ("10", 12.0), ("35", 40.5), ("66", 72.5), ("110", 126.0),
    ("220", 252.0), ("330", 363.0), ("500", 550.0), ("750", 800.0),
])
def test_um(voltage, expected):
    assert um_of(voltage) == expected


def test_voltage_notation_is_tolerant():
    for text in ("110", "110kV", "110KV", "110J", 110, 110.0, " 110 "):
        assert um_of(text) == 126.0


def test_unknown_voltage_rejected():
    with pytest.raises(ValueError):
        um_of("1050")
    with pytest.raises(ValueError):
        um_of("abc")


def test_supported_voltages_sorted():
    values = [float(v) for v in supported_voltages()]
    assert values == sorted(values)
    assert "110" in supported_voltages()


# ---------------------------------------------------------------------------
# 海拔修正
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("altitude", [0, 1000])
def test_no_correction_at_or_below_1000(altitude):
    assert correct_kv(200, altitude) == 200.0


@pytest.mark.parametrize("altitude,factor", [
    (1500, 1.05), (2000, 1.10), (3000, 1.20), (4000, 1.30),
])
def test_correction_rate(altitude, factor):
    # 200kV × 因子恰好是 10kV 的倍数，不用取整
    assert correct_kv(200, altitude) == pytest.approx(200 * factor)


def test_correction_rounds_up_to_step():
    # 483 × 1.2 = 579.6 → 向上取整到 580
    assert correct_kv(483, 3000) == 580.0
    # 451 × 1.1 = 496.1 → 500
    assert correct_kv(451, 2000) == 500.0


def test_internal_insulation_never_corrected():
    assert correct_kv(480, 4000, external=False) == 480.0


def test_none_passthrough():
    assert correct_kv(None, 3000) is None


def test_altitude_range_guard():
    with pytest.raises(ValueError):
        compute("110", altitude_m=-1)
    with pytest.raises(ValueError):
        compute("110", altitude_m=6001)


# ---------------------------------------------------------------------------
# compute()
# ---------------------------------------------------------------------------
def test_missing_data_is_reported_not_invented():
    r = compute("110", altitude_m=3000)
    assert r.items == []
    assert r.has_data is False
    assert any("尚未录入" in w for w in r.warnings)
    assert r.matrix() == [list(r.headers)]


@pytest.fixture
def sample_levels(monkeypatch):
    rows = [
        T.LevelRow("110-T1", "主变压器", "内绝缘", pf_kv=200, li_kv=480,
                   external=False, basis="GB 311.1-2012 表 2"),
        T.LevelRow("110-T2", "主变压器", "外绝缘（湿试）", pf_kv=200, li_kv=450,
                   external=True, basis="GB 311.1-2012 表 2"),
        T.LevelRow("110-SW1", "开关设备", "外绝缘（干试）", pf_kv=200, li_kv=450,
                   external=True, basis="GB 311.1-2012 表 2"),
    ]
    monkeypatch.setattr(T, "LEVELS", {"110": rows})
    return rows


def test_compute_at_1000m_is_baseline(sample_levels):
    r = compute("110", altitude_m=1000)
    assert [it.li_kv for it in r.items] == [480.0, 450.0, 450.0]
    assert r.um_kv == 126.0


def test_compute_corrects_only_external(sample_levels):
    r = compute("110", altitude_m=3000)          # 因子 1.2
    t1, t2, sw = r.items
    assert t1.li_kv == 480.0                     # 内绝缘不动
    assert t1.pf_kv == 200.0
    assert t2.li_kv == 540.0                     # 450 × 1.2
    assert t2.pf_kv == 240.0
    assert sw.li_kv == 540.0


def test_compute_matrix_has_header_and_rows(sample_levels):
    r = compute("110", altitude_m=1000)
    matrix = r.matrix()
    assert matrix[0] == list(r.headers)
    assert len(matrix) == 1 + len(sample_levels)
    assert matrix[1][0] == "主变压器"


def test_compute_reports_notes(sample_levels):
    r = compute("110", altitude_m=3000)
    assert any("外绝缘" in n for n in r.notes)


def test_title_contains_um_and_place(sample_levels):
    r = compute("110", altitude_m=1000, indoor=True)
    assert "126kV" in r.title
    assert "户内" in r.title


# ---------------------------------------------------------------------------
# 数据自检
# ---------------------------------------------------------------------------
def test_check_empty_ok():
    assert check() == []


def test_check_flags_structural_problems(monkeypatch):
    bad = [
        T.LevelRow("DUP", "主变压器", "内绝缘", li_kv=None),          # 缺雷电
        T.LevelRow("DUP", "主变压器", "内绝缘", pf_kv=200, li_kv=480),  # 编号重复
        T.LevelRow("SI", "开关设备", "内绝缘", pf_kv=95, li_kv=185,
                   si_kv=250),                                     # 110kV 不该有操作冲击
    ]
    monkeypatch.setattr(T, "LEVELS", {"110": bad, "999": bad})
    problems = check()
    assert any("编号重复" in p for p in problems)
    assert any("缺雷电冲击" in p for p in problems)
    assert any("不该有操作冲击" in p for p in problems)
    assert any("999kV" in p for p in problems)
