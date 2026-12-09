# -*- coding: utf-8 -*-
"""insulation 计算内核自测：`python -m pytest -q`"""

from __future__ import annotations

import pytest

from insulation import band_label, bands, check, compute, supported_voltages, um_of


# ---------------------------------------------------------------------------
# 电压 / 海拔段
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("voltage,expected", [
    ("6", 7.2), ("10", 12.0), ("35", 40.5), ("110", 126.0),
    ("220", 252.0), ("500", 550.0), ("1000", 1100.0),
])
def test_um(voltage, expected):
    assert um_of(voltage) == expected


def test_voltage_notation_tolerant():
    for text in ("110", "110kV", "110J", 110, 110.0, " 110 "):
        assert um_of(text) == 126.0


def test_unknown_voltage_rejected():
    with pytest.raises(ValueError):
        um_of("1050")


def test_bands_include_base_and_all_segments():
    keys = bands()
    assert keys[0] == "base"
    assert len(keys) == 9
    assert band_label("2500-3000") == "2500＜H≤3000"


def test_unknown_band_rejected():
    with pytest.raises(ValueError):
        compute("110", "9000-9999")


def test_supported_voltages_sorted():
    values = [float(v) for v in supported_voltages()]
    assert values == sorted(values)
    assert len(values) == 11


# ---------------------------------------------------------------------------
# 基本取值
# ---------------------------------------------------------------------------
def test_base_equals_rating():
    r = compute("110", "base")
    rows = {(row.kind, row.part): row.values for row in r.rows}
    assert rows[("工频", "内绝缘")] == ["200", "200", "185", "185"]
    assert rows[("雷电", "内绝缘")] == ["550", "550", "450", "450"]
    assert rows[("工频", "外绝缘")] == ["200", "200", "185", "185"]


def test_3000m_outer_corrected():
    r = compute("110", "2500-3000")
    rows = {(row.kind, row.part): row.values for row in r.rows}
    assert rows[("工频", "外绝缘")] == ["256", "256", "236", "236"]
    assert rows[("雷电", "外绝缘")] == ["705", "705", "575", "575"]
    # 内绝缘不随海拔变
    assert rows[("工频", "内绝缘")] == ["200", "200", "185", "185"]


def test_row_order():
    r = compute("330", "base")
    assert [(row.kind, row.part) for row in r.rows] == [
        ("雷电", "内绝缘"), ("雷电", "外绝缘"),
        ("工频", "内绝缘"), ("工频", "外绝缘"),
        ("操作", "内绝缘"), ("操作", "外绝缘"),
    ]


# ---------------------------------------------------------------------------
# 4 列 / 5 列
# ---------------------------------------------------------------------------
def test_columns_4_for_normal_voltages():
    assert compute("110", "base").columns == [
        "变压器", "高压电器", "避雷器", "支柱绝缘子（湿）"]


def test_columns_5_for_220_and_500():
    assert compute("220", "base").columns == [
        "变压器", "开关电器", "互感器", "避雷器", "支柱绝缘子（湿）"]
    assert compute("500", "base").columns == [
        "变压器", "开关电器", "互感器", "避雷器", "支柱绝缘子（湿）"]


def test_220_split_columns_keep_different_values():
    r = compute("220", "1000-1500")
    rows = {(row.kind, row.part): row.values for row in r.rows}
    # 雷电外绝缘：开关 1116 / 互感器 1010，不能被合并吞掉
    assert rows[("雷电", "外绝缘")] == ["1010", "1116", "1010", "1010", "1010"]


# ---------------------------------------------------------------------------
# 自定义列（页面上的「列」勾选）
# ---------------------------------------------------------------------------
def test_custom_columns_subset():
    r = compute("110", "base", columns=["变压器", "避雷器"])
    assert r.columns == ["变压器", "避雷器"]
    rows = {(row.kind, row.part): row.values for row in r.rows}
    assert rows[("工频", "内绝缘")] == ["200", "185"]


def test_custom_high_voltage_splits_on_220():
    # 220/500 的「高压电器」必须拆开，否则开关/互感器的差异会被吞掉
    r = compute("220", "1000-1500", columns=["变压器", "高压电器"])
    assert r.columns == ["变压器", "开关设备", "互感器"]
    rows = {(row.kind, row.part): row.values for row in r.rows}
    assert rows[("雷电", "外绝缘")] == ["1010", "1116", "1010"]


def test_custom_high_voltage_kept_on_110():
    r = compute("110", "base", columns=["变压器", "高压电器"])
    assert r.columns == ["变压器", "高压电器"]


def test_empty_columns_rejected():
    with pytest.raises(ValueError):
        compute("110", "base", columns=[])


# ---------------------------------------------------------------------------
# 无数据处理
# ---------------------------------------------------------------------------
def test_over_altitude_limit_outer_is_cross():
    # 500kV 上限 4000m：4500-5000 段外绝缘无数据 -> ×；内绝缘是额定值，仍在
    r = compute("500", "4500-5000")
    rows = {(row.kind, row.part): row.values for row in r.rows}
    assert all(v == "×" for v in rows[("工频", "外绝缘")])
    assert all(v == "×" for v in rows[("雷电", "外绝缘")])
    assert rows[("工频", "内绝缘")] == ["680"] * 5


def test_segment_with_all_dashes_is_cross():
    # 500kV 在 4000-4500 段导则全给 "—"
    r = compute("500", "4000-4500")
    rows = {(row.kind, row.part): row.values for row in r.rows}
    assert all(v == "×" for v in rows[("工频", "外绝缘")])
    assert rows[("工频", "内绝缘")] == ["680"] * 5


def test_partial_dash_kept():
    # 220kV 操作冲击只有变压器有值，其余按规范保留 "—"
    r = compute("220", "base")
    rows = {(row.kind, row.part): row.values for row in r.rows}
    assert rows[("操作", "内绝缘")] == ["750", "—", "—", "—", "—"]


# ---------------------------------------------------------------------------
# 提示与自检
# ---------------------------------------------------------------------------
def test_1000_1500_has_hint():
    r = compute("110", "1000-1500")
    assert any("4.1" in note for note in r.notes)


def test_title_contains_band():
    r = compute("110", "2500-3000")
    assert "2500＜H≤3000" in r.title
    assert "126kV" in r.title


def test_matrix_header():
    r = compute("110", "base")
    matrix = r.matrix()
    assert matrix[0] == list(r.headers)
    assert len(matrix) == 1 + len(r.rows)


def test_check_clean():
    assert check() == []
