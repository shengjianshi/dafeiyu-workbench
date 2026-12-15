# -*- coding: utf-8 -*-
"""clearance 模块自测：`python -m pytest -q`。

每个断言都对应规范表格里的一个格子或一条换算关系，改代码前先看这里。

口径（2026-12-04 与设计人确认）：
  * 3~20kV：用 DL/T 5352 的 A1/A2/B1/B2/C/D 记号。基准值取表 5.1.2-1 / 表 5.1.4
    （与 GB 50053 表 4.2.1 在 1000m 处数值相同），海拔修正按 1%/100m。
  * 35~500kV：表 5.1.2-1 / 表 5.1.4 + 附录 A 表 A.0.1 查表，>4000m 指数外推。
  * 0.4kV：暂缓，默认口径下会拒绝计算，只允许 standard="gb" 显式调用。
"""

import os
import unittest

from clearance import (
    Column, build_cad_dxf, build_cad_tables, build_tables, compute,
    parse_column, supported_voltages, write_cad_dxf,
)

# GB 50053 表 4.2.1 的行顺序（无孔固定遮拦只有室内、套管至户外地面只有室外）
GB_KEYS_OUT = ["A", "B1", "C", "C0", "D", "E"]
GB_KEYS_IN = ["A", "B1", "B2", "C", "C0", "D"]


def gb(res, key):
    return res.value(key)


class TestDLT_3to20kV(unittest.TestCase):
    """3~20kV 走 DL/T 记号：A1/A2/B1/B2/C/D。"""

    def test_10kv_1000m_is_table_value(self):
        r = compute(10, 1000)
        self.assertIn("DL/T", r.standard)
        self.assertEqual(r.mode, "table")
        self.assertEqual(r.a_correction_mm, 0)
        self.assertEqual(r.value("A1"), 200)
        self.assertEqual(r.value("A2"), 200)
        self.assertEqual(r.value("B1"), 950)
        self.assertEqual(r.value("B2"), 300)
        self.assertEqual(r.value("C"), 2700)
        self.assertEqual(r.value("D"), 2200)
        self.assertEqual([it.symbol for it in r.items],
                         ["A1", "A2", "B1", "B2", "C", "D"])

    def test_10kv_5000m_outdoor(self):
        """5000m 已超过 4000m，A1/A2 改按 Q/GDW 13001-2025 表 6 取值。"""
        r = compute(10, 5000)
        self.assertEqual(r.mode, "qgdw")
        self.assertEqual(r.value("A1"), 330)   # 表 6 相对地 327 → 向上取整到 5mm
        self.assertEqual(r.value("A2"), 330)   # 表 6 相间 327 → 330
        self.assertEqual(r.value("B1"), 1080)  # 330 + 750
        self.assertEqual(r.value("B2"), 430)   # 330 + 100
        self.assertEqual(r.value("C"), 2830)   # 330 + 2500
        self.assertEqual(r.value("D"), 2330)   # 330 + 2000
        self.assertTrue(any("Q/GDW" in w for w in r.warnings))

    def test_10kv_5000m_indoor(self):
        """屋内仍按屋外 A1 的比例缩放（Q/GDW 的表是户外设备）。"""
        r = compute(10, 5000, indoor=True)
        self.assertEqual(r.a_mm, 210)          # 125 × 330/200 = 206.3 → 210
        self.assertEqual(r.value("A1"), 210)
        self.assertEqual(r.value("A2"), 210)
        self.assertEqual(r.value("B1"), 960)
        self.assertEqual(r.value("B2"), 310)
        self.assertEqual(r.value("C"), 2510)   # 210 + 2300
        self.assertEqual(r.value("D"), 2010)
        self.assertEqual(r.value("E"), 4000)

    def test_15kv_1000m(self):
        r = compute(15, 1000)
        self.assertEqual(r.value("A1"), 300)
        self.assertEqual(r.value("B1"), 1050)
        self.assertEqual(r.value("B2"), 400)
        self.assertEqual(r.value("C"), 2800)
        self.assertEqual(r.value("D"), 2300)

    def test_gb_parity_at_1000m(self):
        """同一电压 1000m 处，两张表数值相同，只是标签不同。"""
        dlt = compute(10, 1000)
        gb_ = compute(10, 1000, standard="gb")
        self.assertEqual(dlt.value("A1"), gb_.value("A"))
        self.assertEqual(dlt.value("B1"), gb_.value("C"))   # DL/T B1 = GB 至可拆卸栅栏
        self.assertEqual(dlt.value("B2"), gb_.value("B1"))  # DL/T B2 = GB 至遮护物
        self.assertEqual(dlt.value("C"), gb_.value("C0"))   # DL/T C  = GB 至地（楼）面
        self.assertEqual(dlt.value("D"), gb_.value("D"))

    def test_0p4kv_not_in_dlt_table(self):
        """0.4kV 不在 DL/T 主表里，自动落到 GB 独立表。"""
        with self.assertRaises(ValueError):
            compute(0.4, 1000, standard="dlt")
        r = compute(0.4, 1000, indoor=True)
        self.assertEqual(r.scheme, "gb")
        self.assertEqual([it.key for it in r.items], GB_KEYS_IN)
        self.assertEqual([it.key for it in compute(0.4, 1000).items], GB_KEYS_OUT)


class TestLowVoltage0p4(unittest.TestCase):
    """0.4kV 单独一张表：GB 50053-2013 表 4.2.1 的原行项目。"""

    def test_auto_routes_to_gb_scheme(self):
        r = compute(0.4, 1000)
        self.assertTrue(r.is_low_voltage)
        self.assertEqual(r.scheme, "gb")
        self.assertIn("GB 50053", r.standard)
        self.assertIn("GB 50053", r.title)
        self.assertIsNone(r.value("A1"))      # 与 DL/T 记号完全分开
        self.assertIsNone(r.value("A2"))

    def test_indoor_base_is_20_not_125(self):
        """GB 50053 表 4.2.1 中 ≤1kV 室内 A = 20mm（125mm 是 10kV 室内的值）。"""
        r = compute(0.4, 1000, indoor=True)
        self.assertEqual(r.a_base_mm, 20)
        self.assertEqual(r.a_mm, 20)
        self.assertEqual(gb(r, "B1"), 100)     # 遮护物
        self.assertEqual(gb(r, "B2"), 50)      # 无孔固定遮拦
        self.assertEqual(gb(r, "C"), 800)      # 至可拆卸栅栏
        self.assertEqual(gb(r, "C0"), 2500)    # 至地（楼）面
        self.assertEqual(gb(r, "D"), 1875)

    def test_2800m_outdoor(self):
        r = compute(0.4, 2800, round_to=1)
        self.assertAlmostEqual(r.a_mm, 89)     # 75 + 13.5 = 88.5 → 89
        r5 = compute(0.4, 2800)
        self.assertEqual(r5.a_mm, 90)          # 默认 5mm 向上取整
        self.assertEqual(gb(r5, "B1"), 190)    # 175 + 13.5 → 190
        self.assertEqual(gb(r5, "C"), 840)     # 825 + 13.5 → 840
        self.assertEqual(gb(r5, "D"), 2000)    # D 不修正（未标符号）
        self.assertEqual(gb(r5, "E"), 3650)

    def test_2800m_indoor(self):
        r = compute(0.4, 2800, indoor=True)
        self.assertEqual(r.a_mm, 25)           # 20 + 3.6 → 25
        self.assertEqual(gb(r, "B1"), 105)     # 100 + 3.6 → 105
        self.assertEqual(gb(r, "C"), 805)      # 800 + 3.6 → 805

    def test_supported_voltages_are_separate(self):
        self.assertNotIn("0.4", supported_voltages())
        self.assertEqual(supported_voltages(scheme="gb"), ["0.4"])


class TestDLT_35to500kV(unittest.TestCase):
    """35~500kV：表 5.1.2-1 / 表 5.1.4 + 附录 A 表 A.0.1。"""

    def test_35kv_4000m_outdoor(self):
        r = compute(35, 4000)
        self.assertEqual(r.mode, "table")
        self.assertEqual(r.a_mm, 500)
        self.assertEqual(r.value("A1"), 500)
        self.assertEqual(r.value("A2"), 500)
        self.assertEqual(r.value("B1"), 1250)
        self.assertEqual(r.value("B2"), 600)
        self.assertEqual(r.value("C"), 3000)
        self.assertEqual(r.value("D"), 2500)

    def test_110kv_4000m_outdoor(self):
        r = compute("110J", 4000)
        self.assertEqual(r.a_mm, 1250)
        self.assertEqual(r.value("A2"), 1390)  # 1000 × 1250/900 = 1388.9 → 1390
        self.assertEqual(r.value("B1"), 2000)
        self.assertEqual(r.value("B2"), 1350)
        self.assertEqual(r.value("C"), 3750)
        self.assertEqual(r.value("D"), 3250)

    def test_66kv_keeps_minus_50_offset(self):
        r = compute(66, 4000)
        self.assertEqual(r.a_mm, 880)
        self.assertEqual(r.value("C"), 3330)   # 880 + 2450
        self.assertEqual(r.value("D"), 2830)   # 880 + 1950
        self.assertTrue(any("50mm" in w for w in r.warnings))

    def test_35kv_1000m_indoor_matches_table(self):
        r = compute(35, 1000, indoor=True)
        self.assertEqual(r.value("A1"), 300)
        self.assertEqual(r.value("A2"), 300)
        self.assertEqual(r.value("B1"), 1050)
        self.assertEqual(r.value("B2"), 400)
        self.assertEqual(r.value("C"), 2600)
        self.assertEqual(r.value("D"), 2100)
        self.assertEqual(r.value("E"), 4000)

    def test_35kv_4000m_indoor_scaled(self):
        r = compute(35, 4000, indoor=True)
        self.assertEqual(r.value("A1"), 375)   # 300 × 1.25
        self.assertEqual(r.value("A2"), 375)
        self.assertEqual(r.value("B2"), 475)
        self.assertEqual(r.value("C"), 2675)   # 375 + 2300
        self.assertEqual(r.value("D"), 2175)
        self.assertEqual(r.value("E"), 4000)   # 屋外 C=3000 < 4500

    def test_500kv_c_fixed(self):
        r = compute("500J", 1000)
        self.assertEqual(r.value("C"), 7500)
        r2 = compute("500J", 3000)             # 超出 2500m 档 → 指数外推
        self.assertEqual(r2.mode, "extrapolated")
        self.assertEqual(r2.value("C"), 7500)

    def test_220j_table_band(self):
        self.assertEqual(compute("220J", 3800).a_mm, 2330)
        # 2400<H<=2500 档原表印 2190（疑似笔误），查表照取原值
        self.assertEqual(compute("220J", 2500).a_mm, 2190)

    def test_qgdw_high_altitude(self):
        """4000m 以上按 Q/GDW 13001-2025 表 6/表 7 的 500m 档（相对地/相间）。"""
        cases = {
            (10, 4500): (310, 310),          # 表 6
            (10, 5000): (330, 330),          # 327 向上取整到 5mm
            (35, 4500): (520, 520),
            (35, 5000): (540, 540),
            (66, 4500): (900, 900),
            ("110J", 4500): (1320, 1420),    # 表 7 的 110J
            ("110J", 5000): (1380, 1480),
            ("220J", 4500): (2435, 2635),
            ("220J", 5000): (2520, 2720),
            ("330J", 4500): (4500, 4880),
            ("330J", 5000): (4850, 5140),
        }
        for (voltage, alt), (a1, a2) in cases.items():
            r = compute(voltage, alt)
            self.assertEqual(r.mode, "qgdw", f"{voltage} @{alt}m")
            self.assertEqual(r.value("A1"), a1, f"{voltage} @{alt}m A1")
            self.assertEqual(r.value("A2"), a2, f"{voltage} @{alt}m A2")
            self.assertTrue(any("Q/GDW" in w for w in r.warnings))

    def test_qgdw_takes_upper_band(self):
        """500m 一档、取上限：4001m 用 4500m 档。"""
        self.assertEqual(compute(35, 4001).value("A1"), 520)
        self.assertEqual(compute(35, 4500).value("A1"), 520)
        self.assertEqual(compute(35, 4501).value("A1"), 540)

    def test_qgdw_missing_voltage_keeps_fit(self):
        """表里没有的（500J、110kV 非 J、3/15kV）继续用原来的算法。"""
        self.assertEqual(compute("500J", 4500).mode, "extrapolated")
        self.assertEqual(compute(110, 4500, grounding="N").mode, "linear")
        self.assertEqual(compute(3, 4500).mode, "linear")
        self.assertEqual(compute(15, 4500).mode, "linear")

    def test_qgdw_beyond_5000_uses_exponential(self):
        """>5000m 沿用原来的指数拟合，锚点取 5000m 的表值，保证不跳变。"""
        a5000 = compute(35, 5000).a_mm
        r = compute(35, 5500)
        self.assertEqual(r.mode, "extrapolated")
        self.assertGreater(r.a_mm, a5000)
        self.assertLess(abs(r.a_mm - a5000 * 1.05), 10)   # 约 5% 的增量
        self.assertTrue(any("指数拟合" in w for w in r.warnings))
        # 110J 同样连续
        a = compute("110J", 5000).value("A1")
        b = compute("110J", 5100).value("A1")
        self.assertGreater(b, a)
        self.assertLessEqual(b - a, 25)

    def test_qgdw_matches_base_tables_at_1000m(self):
        """Q/GDW 表 6 的 1000m 行应与表 5.1.2-1 一致（数据录入自检）。"""
        from clearance import tables as T
        pairs = (("6", "3~10"), ("10", "3~10"), ("20", "15~20"),
                 ("35", "35"), ("66", "66"), ("110J", "110J"))
        for qcol, col in pairs:
            a1, a2 = T.QGDW_ARC[1000][qcol]
            self.assertEqual(a1, T.OUTDOOR[col]["A1"], f"{qcol} A1")
            self.assertEqual(a2, T.OUTDOOR[col]["A2"], f"{qcol} A2")

    def test_fit_residuals_are_small(self):
        from clearance.core import _fit_stats
        for col in ("35", "66", "110J", "220J", "330J", "500J"):
            _k, resid, _hl, _al = _fit_stats(col)
            self.assertLess(resid, 3.5, f"{col} 指数拟合残差 {resid:.2f}% 偏大")

    def test_table_boundaries(self):
        self.assertEqual(compute("110J", 1000).a_mm, 900)
        self.assertEqual(compute("110J", 1001).a_mm, 910)
        self.assertEqual(compute("110J", 1100).a_mm, 910)
        self.assertEqual(compute("110J", 1101).a_mm, 920)

    def test_base_tables_reproduce_at_1000m(self):
        """1000m 及以下必须原样复现表 5.1.2-1 与表 5.1.4 的每一个格子。"""
        from clearance import tables as T

        outdoor_args = {
            "3~10": (3, None), "15~20": (15, None), "35": (35, None),
            "66": (66, None), "110J": ("110J", None), "110": (110, "N"),
            "220J": ("220J", None), "330J": ("330J", None), "500J": ("500J", None),
        }
        for col, (volt, gnd) in outdoor_args.items():
            r = compute(volt, 1000, grounding=gnd)
            for sym in ("A1", "A2", "B1", "B2", "C", "D"):
                self.assertEqual(r.value(sym), T.OUTDOOR[col][sym],
                                 f"屋外 {col} {sym}")

        for col in T.INDOOR_ORDER:
            r = compute(col, 1000, indoor=True)
            for sym in ("A1", "A2", "B1", "B2", "C", "D", "E"):
                self.assertEqual(r.value(sym), T.INDOOR[col][sym],
                                 f"屋内 {col} {sym}")

    def test_a2_equals_a1_when_bases_equal(self):
        """35kV、66kV 的基准 A2=A1，修正后也必须相等（外推时不能因取整差几毫米）。"""
        for alt in (3000, 4000, 4500):
            r = compute(35, alt)
            self.assertEqual(r.value("A1"), r.value("A2"), f"35kV @{alt}m")
            r_in = compute(35, alt, indoor=True)
            self.assertEqual(r_in.value("A1"), r_in.value("A2"), f"35kV 屋内 @{alt}m")

    def test_to_html_has_merged_header(self):
        """粘进 Word 要的是带合并单元格的 HTML 表格。"""
        table = build_tables(3000, ["110J户内", "110J"])[0]
        html = table.to_html()
        self.assertIn("<table", html)
        self.assertIn('colspan="2"', html)      # 110kV 横跨户内/户外
        self.assertIn('rowspan="2"', html)      # 符号、适用范围纵跨两行
        self.assertIn(">1090<", html)           # 110J 户内 A1 @3000m
        self.assertIn(">5000<", html)           # E 行

    def test_to_docx_font_and_indent(self):
        """导出的 docx 必须是 12pt(小四)、首行缩进 0、带合并表头。"""
        import os
        import tempfile
        import zipfile

        table = build_tables(3000, ["110J户内", "110J"])[0]
        path = os.path.join(tempfile.gettempdir(), "clr_test.docx")
        table.to_docx(path, notes=["备注测试"])
        try:
            with zipfile.ZipFile(path) as zf:
                xml = zf.read("word/document.xml").decode("utf-8")
            self.assertIn('w:sz w:val="24"', xml)          # 12pt = 24 半磅
            self.assertIn('w:ind w:left="0" w:firstLine="0"', xml)
            self.assertIn('w:vMerge w:val="restart"', xml)  # 纵向合并
            self.assertIn('w:gridSpan w:val="2"', xml)      # 横向合并
            self.assertIn("1090", xml)
            self.assertIn("备注测试", xml)
        finally:
            os.remove(path)

    def test_to_html_with_notes(self):
        tables = build_tables(2800, ["0.4"])
        html = tables[0].to_html(notes=tables[0].notes)
        self.assertIn("备注：0.4kV", html)

    def test_all_values_on_5mm_grid(self):
        """所有输出数值都必须是 5 的整数倍（向上取整）。"""
        volts = (3, 6, 10, 15, 20, 35, 66, "110J", 110, "220J", "330J", "500J", "750")
        for v in volts:
            for alt in (0, 1000, 2800, 4000, 4500, 5000, 5500):
                for indoor in (False, True):
                    try:
                        r = compute(v, alt, indoor=indoor)
                    except ValueError:
                        continue
                    for item in r.items:
                        self.assertEqual(
                            item.value_mm % 5, 0,
                            f"{v} @{alt}m {'屋内' if indoor else '屋外'} {item.key} = {item.value_mm}")

    def test_errors(self):
        with self.assertRaises(ValueError):
            compute(330, 2000, indoor=True)
        with self.assertRaises(ValueError):
            compute(25, 1000)
        with self.assertRaises(ValueError):
            compute(35, 7000)
        with self.assertRaises(ValueError):
            compute(66, 1000, grounding="J")


class TestTable(unittest.TestCase):
    """出表：输入海拔 + 若干列，输出一张"修正后安全净距"表（两级表头）。"""

    def test_reproduces_sheet_3_3_7_at_2800m(self):
        """与设计说明 表3.3-7（2800m）对照。

        110kV / 35kV 逐格一致；10kV 一列已按新口径改用 Q/GDW 13001-2025 的
        500m 档（3000m 档），因此比原表大：A1 150→165、240→260。
        """
        table = build_tables(
            2800, ["110J户内", "110J", "35户内", "35", "10户内", "10"])[0]
        got = [(sym, values) for sym, _scope, values in table.rows]
        self.assertEqual(got, [
            ("A1", [1070, 1130, 345, 460, 165, 260]),
            ("A2", [1130, 1260, 345, 460, 165, 260]),
            ("B1", [1820, 1880, 1095, 1210, 915, 1010]),
            ("B2", [1170, 1230, 445, 560, 265, 360]),
            ("C", [3370, 3630, 2645, 2960, 2500, 2760]),
            ("D", [2870, 3130, 2145, 2460, 1965, 2260]),
            ("E", [5000, None, 4000, None, 4000, None]),
        ])

    def test_c_never_below_2500(self):
        """所有电压等级、所有海拔、屋内屋外，C 都不得小于 2500。"""
        for v in (3, 6, 10, 15, 20, 35, 66, "110J", "220J", "330J", "500J", "750"):
            for alt in (0, 1000, 2000, 2800, 4000):
                r = compute(v, alt)
                self.assertGreaterEqual(r.value("C"), 2500, f"{v} 户外 @{alt}m")
                if r.value("E") is not None:          # 有屋内数据才检查屋内
                    ri = compute(v, alt, indoor=True)
                    self.assertGreaterEqual(ri.value("C"), 2500, f"{v} 屋内 @{alt}m")

    def test_two_level_header(self):
        table = build_tables(2800, ["110J户内", "110J", "35户内", "35"])[0]
        self.assertEqual(table.groups,
                         [("110kV", ["户内", "户外"]), ("35kV", ["户内", "户外"])])
        self.assertEqual(table.header_rows[0],
                         ["符号", "适用范围", "110kV", "", "35kV", ""])
        self.assertEqual(table.header_rows[1],
                         ["", "", "户内", "户外", "户内", "户外"])
        self.assertEqual(table.spans,
                         [(0, 0, 2, 1), (0, 1, 2, 1), (0, 2, 1, 2), (0, 4, 1, 2)])

    def test_flat_headers(self):
        table = build_tables(2800, ["110J户内", "110J", "35户内", "35"])[0]
        self.assertEqual(table.headers,
                         ("符号", "适用范围", "110kV 户内", "110kV 户外",
                          "35kV 户内", "35kV 户外"))
        self.assertIn("2800", table.title)
        self.assertIn("单位：mm", table.title)

    def test_e_row_only_when_indoor(self):
        outdoor = build_tables(3000, ["35", "110J"])[0]
        self.assertNotIn("E", [s for s, _sc, _v in outdoor.rows])
        mixed = build_tables(3000, ["35户内", "35"])[0]
        self.assertIn("E", [s for s, _sc, _v in mixed.rows])
        e_row = next(v for s, _sc, v in mixed.rows if s == "E")
        self.assertIsNone(e_row[1])           # 户外列没有 E

    def test_empty_cells_are_slash(self):
        """没有值的格子（E 行户外、750 的 A1″ 等）统一填 "/"。"""
        table = build_tables(3000, ["35户内", "35"])[0]
        idx = [sym for sym, _s, _v in table.rows].index("E")
        row = table.body_matrix()[idx]
        self.assertEqual(row[2], "4000")     # 户内
        self.assertEqual(row[3], "/")        # 户外
        mixed = build_tables(3000, ["500J", "750"])[0]
        a1pp = [sym for sym, _s, _v in mixed.rows].index("A1″")
        self.assertEqual(mixed.body_matrix()[a1pp][2], "/")   # 500kV 列没有 A1″

    def test_to_matrix_two_header_rows(self):
        table = build_tables(3000, ["35"])[0]
        matrix = table.to_matrix()
        self.assertEqual(matrix[0], table.header_rows[0])
        self.assertEqual(matrix[1], table.header_rows[1])
        self.assertEqual(len(matrix), 2 + len(table.rows))
        self.assertEqual(matrix[2][0], "A1")

    def test_0p4_gets_its_own_table(self):
        tables = build_tables(3000, ["0.4", "35"])
        self.assertEqual(len(tables), 2)
        self.assertEqual(tables[0].scheme, "dlt")
        self.assertEqual(tables[1].scheme, "gb")
        self.assertEqual(len(tables[1].columns), 1)
        self.assertIn("0.4kV", tables[1].title)

    def test_parse_column_variants(self):
        self.assertTrue(parse_column("35户内").indoor)
        self.assertTrue(parse_column("35(户内)").indoor)
        self.assertTrue(parse_column("35屋内").indoor)
        self.assertTrue(parse_column((35, True)).indoor)
        self.assertFalse(parse_column("35").indoor)
        self.assertEqual(parse_column("110J").label, "110kV(J)（户外）")
        self.assertEqual(Column(35, custom_label="35kV I 段").label, "35kV I 段")

    def test_notes_are_column_scoped(self):
        table = build_tables(4000, ["66", "110J"])[0]
        self.assertTrue(any(n.startswith("66kV（户外）：") and "50mm" in n
                            for n in table.notes))

    def test_custom_label(self):
        table = build_tables(3000, [Column(35, custom_label="35kV 母线段")])[0]
        self.assertTrue(any("35kV 母线段" in h for h in table.headers))
        self.assertEqual(table.groups[0][0], "35kV 母线段")


class TestUHVDC750(unittest.TestCase):
    """750kV：表 5.1.2-2 基准 + 表 A.0.2-1（500m 一档）。"""

    def test_1000m_baseline(self):
        r = compute(750, 1000)
        self.assertEqual(r.value("A1"), 4800)    # A′1
        self.assertEqual(r.value("A1s"), 5500)   # A″1
        self.assertEqual(r.value("A2"), 7200)
        self.assertEqual(r.value("B1"), 6250)
        self.assertEqual(r.value("B2"), 5600)
        self.assertEqual(r.value("C"), 12000)
        self.assertEqual(r.value("D"), 7500)

    def test_3000m_matches_table(self):
        r = compute(750, 3000)
        self.assertEqual(r.mode, "table")
        self.assertEqual(r.value("A1"), 6000)
        self.assertEqual(r.value("A1s"), 6600)
        self.assertEqual(r.value("A2"), 8800)
        self.assertEqual(r.value("B1"), 7350)
        self.assertEqual(r.value("B2"), 6700)
        self.assertEqual(r.value("D"), 8600)

    def test_takes_upper_tier(self):
        """500m 一档，按上限查取：1200m 用 1500m 档。"""
        r = compute(750, 1200)
        self.assertEqual(r.value("A1"), 5100)
        self.assertEqual(r.value("B1"), 6500)
        self.assertEqual(compute(750, 1500).value("A1"), 5100)
        self.assertEqual(compute(750, 1501).value("A1"), 5400)   # 跳到 2000m 档

    def test_derived_rows_are_consistent(self):
        """B1/B2/D 必须由 A″1 推出（表 5.1.2-2 备注）。"""
        for alt in (1000, 1500, 2000, 2500, 3000):
            r = compute(750, alt)
            a1s = r.value("A1s")
            self.assertEqual(r.value("B1"), a1s + 750, f"B1 @{alt}m")
            self.assertEqual(r.value("B2"), a1s + 100, f"B2 @{alt}m")
            self.assertEqual(r.value("D"), a1s + 2000, f"D @{alt}m")
            self.assertEqual(r.value("C"), 12000, f"C @{alt}m")

    def test_extrapolation_above_3000m(self):
        r = compute(750, 3500)
        self.assertEqual(r.mode, "extrapolated")
        self.assertGreater(r.value("A1"), 6000)
        self.assertLess(r.value("A1"), 6000 * 1.15)
        self.assertTrue(any("表 A.0.2-1" in w for w in r.warnings))

    def test_indoor_is_rejected(self):
        with self.assertRaises(ValueError):
            compute(750, 3000, indoor=True)

    def test_1000kv_not_supported(self):
        with self.assertRaises(ValueError):
            compute(1000, 3000)

    def test_table_gets_extra_a1_row(self):
        table = build_tables(3000, ["500J", "750"])[0]
        symbols = [sym for sym, _scope, _v in table.rows]
        self.assertEqual(symbols, ["A1", "A1″", "A2", "B1", "B2", "C", "D"])
        self.assertIn("750kV 户外", table.headers)
        # 没有 750 列时不应多出这一行
        plain = build_tables(3000, ["500J", "35"])[0]
        self.assertNotIn("A1″", [sym for sym, _s, _v in plain.rows])


class TestCadExport(unittest.TestCase):
    """「导出到CAD」：生成的 DXF + 原生剪贴板数据与截图表格一致。"""

    def test_35kv_3000_outdoor_matches_screenshot(self):
        tabs = build_cad_tables(3000, ["35"])
        self.assertEqual(len(tabs), 1)
        t = tabs[0]
        self.assertEqual(t.title, "各配电装置的最小安全净距按海拔3000m修正如下。")
        self.assertEqual([h[0] for h in t.headers],
                         ["A1", "A2", "B1", "B2", "C", "D"])
        self.assertEqual(t.rows, [("35kV(户外)",
                                   ["470", "470", "1220", "570", "2970", "2470"])])

    def test_multiple_levels_merge_into_one_table(self):
        tabs = build_cad_tables(3000, ["110J", "35", "35户内"])
        self.assertEqual(len(tabs), 1)
        t = tabs[0]
        self.assertEqual(t.title, "各配电装置的最小安全净距按海拔3000m修正如下。")
        self.assertEqual([row[0] for row in t.rows],
                         ["110kV(户外)", "35kV(户内)", "35kV(户外)"])
        self.assertEqual([h[0] for h in t.headers],
                         ["A1", "A2", "B1", "B2", "C", "D", "E"])
        # 户内行有 E，户外行显示 /
        by_label = {label: vals for label, vals in t.rows}
        self.assertEqual(by_label["35kV(户外)"][-1], "/")
        self.assertNotEqual(by_label["35kV(户内)"][-1], "/")

    def test_750_adds_uhv_column(self):
        t = build_cad_tables(3000, ["750"])[0]
        self.assertEqual([h[0] for h in t.headers],
                         ["A1", "A1″", "A2", "B1", "B2", "C", "D"])
        self.assertNotIn("E", [h[0] for h in t.headers])

    def test_04kv_separate_table_with_distinct_headers(self):
        tabs = build_cad_tables(3000, ["0.4户内", "0.4"])
        self.assertEqual(len(tabs), 1)
        t = tabs[0]
        self.assertEqual(t.title, "各配电装置的最小安全净距按海拔3000m修正如下。")
        self.assertEqual([h[0] for h in t.headers],
                         ["A", "B", "B", "C", "—", "—", "—"])
        # 两个 B 和无符号行要靠第二行适用范围区分
        self.assertEqual(t.headers[1], ("B", "遮护"))
        self.assertEqual(t.headers[2], ("B", "无孔固定遮栏"))
        self.assertEqual([row[0] for row in t.rows],
                         ["0.4kV(户内)", "0.4kV(户外)"])
        self.assertEqual(t.rows[0][1][0], "25")
        self.assertEqual(t.rows[1][1][0], "90")

    def test_dxf_contains_native_entities_and_style(self):
        """生成的是 R12 DXF（GBK）：原生 LINE/TEXT、宋体样式、颜色照截图。"""
        data = build_cad_dxf(3000, ["35", "0.4"])
        text = data.decode("gbk")
        self.assertIn("$ACADVER\r\n1\r\nAC1009", text)
        self.assertIn("gbenor.shx", text)
        self.assertIn("gbcbig.shx", text)
        self.assertIn("JJB_TXT", text)
        self.assertIn("各配电装置的最小安全净距按海拔3000m修正如下。", text)
        self.assertIn("470", text)
        self.assertIn("1220", text)
        self.assertGreater(text.count("\r\nLINE\r\n"), 15)
        self.assertGreater(text.count("\r\nTEXT\r\n"), 15)
        self.assertIn("\r\n1\r\n35kV(户外)\r\n", text)
        # 字体：工程字 gbenor + gbcbig，宽度因子 1；颜色全部 ByLayer(256)
        self.assertIn("\r\n41\r\n1.0000\r\n", text)
        entities = text.split("ENTITIES", 1)[1]
        self.assertIn("\r\n62\r\n256\r\n", entities)
        self.assertNotIn("\r\n62\r\n1\r\n", entities)
        self.assertNotIn("\r\n62\r\n7\r\n", entities)
        # 数据字高 350，最小字高不低于 300
        self.assertIn("\r\n40\r\n350.0000\r\n", text)
        self.assertIn("\r\n40\r\n300.0000\r\n", text)
        self.assertNotIn("\r\n40\r\n255.0000\r\n", text)
        self.assertNotIn("\r\n40\r\n210.0000\r\n", text)
        self.assertNotIn("\r\n40\r\n250.0000\r\n", text)

    def test_dxf_keeps_double_prime(self):
        """A1″ 的 ″ 在 GBK 里能编，直接保留。"""
        text = build_cad_dxf(3000, ["750"]).decode("gbk")
        self.assertIn("A1″", text)

    def test_native_clipboard_blob(self):
        """CAD 原生剪贴板结构：两个 MAX_PATH 路径 + R15。"""
        from clearance.cad import native_clipboard_blob
        p = r"C:\Temp\FatFishWorkbench\clearance_cad_test.dxf"
        blob = native_clipboard_blob(p)
        self.assertEqual(len(blob), 1120)
        self.assertEqual(blob[0:520].decode("utf-16-le").rstrip("\x00"), p)
        self.assertEqual(blob[520:1040].decode("utf-16-le").rstrip("\x00"), p)
        self.assertEqual(blob[1040:1046].decode("utf-16-le"), "R15")

    def test_write_cad_dxf_to_path(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            p = write_cad_dxf(3000, ["35"], path=os.path.join(folder, "x.dxf"))
            self.assertEqual(p.read_bytes(), build_cad_dxf(3000, ["35"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)

