# -*- coding: utf-8 -*-
"""接地设计页「导出接地图」：grounding_plan_cad 自测（需要 ezdxf，缺了跳过）。"""
import tempfile
import unittest
from collections import Counter
from pathlib import Path

try:
    import ezdxf  # noqa: F401
    _HAVE_EZDXF = True
except Exception:  # noqa: BLE001
    _HAVE_EZDXF = False

from grounding import design as gd


def _make_last(with_measures=True):
    """默认算例 74×53 / ρ450×1.4 / I_G4.11 / 有效接地 → 页面快照的那几个字段。"""
    lay = gd.station_layout(74.0, 53.0)
    secs = gd.min_sections(4.11, 1.0)
    bar = gd.select_flat_bar(secs.grid_mm2, 40)
    grid = gd.resistance_a03(lay, 450.0, 2.2, bar.width_mm, 1.4)
    target = gd.effective_gpr_cap(2000.0, 3000.0) / (4.11 * 1000.0)
    last = dict(layout=lay, L=74.0, W=53.0, deep=None, ion=False, ion_plan=None,
                rho2_in=10.0, h2_in=10.0)
    if with_measures:
        ion = gd.ion_replace_until_pass(lay, grid.rho_design, grid.R_n, target,
                                        gd.DEFAULT_FILL, gd.ROD_LENGTH_M,
                                        gd.ROD_DIAMETER_MM, 0.20)
        deep = gd.deep_wells_until(lay, 450.0, 10.0, 10.0, ion.R_total, target,
                                   gd.DEEP_WELL_DIAMETER_M, None, False)
        last.update(ion=True, ion_plan=ion, deep=deep)
    return last


@unittest.skipUnless(_HAVE_EZDXF, "需要 ezdxf")
class TestGroundingPlanCad(unittest.TestCase):
    def test_export_contains_all_symbols_and_special_annotations(self):
        from grounding_plan_cad import build_grounding_plan_dxf

        import dataclasses
        last = _make_last(True)
        # 演示口径（主人选『示意』）：96 个电极位里换 24 根离子 → 72垂 + 24离 + 3井 + 2检查井
        last['ion_plan'] = dataclasses.replace(last['ion_plan'], replaced=24)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "plan.dxf"
            path = build_grounding_plan_dxf(last, out)
            self.assertTrue(Path(path).is_file())
            doc = ezdxf.readfile(str(path))
            msp = doc.modelspace()
            c = Counter(e.dxftype() for e in msp)
            self.assertEqual(c["INSERT"], 105)   # 72垂+24离+3井+2检查井 +4图例
            self.assertEqual(c["DIMENSION"], 22)
            self.assertEqual(c["MULTILEADER"], 4)
            self.assertEqual(c["TEXT"], 9)

            ins = Counter((e.dxf.name, round(e.dxf.xscale, 1)) for e in msp.query("INSERT"))
            self.assertEqual(ins[("垂直接地极", 2.0)], 72)
            self.assertEqual(ins[("离子接地极", 2.0)], 24)
            self.assertEqual(ins[("接地深井", 2.0)], 3)
            self.assertEqual(ins[("接地检查井", 2.0)], 2)
            self.assertEqual(ins[("垂直接地极", 3.0)], 1)

            dim0 = list(msp.query("DIMENSION"))[0]
            self.assertEqual(dict(dim0.override().dimstyle_attribs),
                             {"dimzin": 0, "dimdec": 1, "dimlfac": 0.001, "dimscale": 500.0})
            heights = Counter(round(e.dxf.height) for e in msp.query("TEXT"))
            self.assertEqual(heights, Counter({1500: 4, 1750: 3, 3500: 1, 2250: 1}))

            for e in msp.query("MULTILEADER"):
                self.assertEqual(e.context.char_height, 1750.0)
                self.assertAlmostEqual(e.context.mtext.line_spacing_factor,
                                       0.6857142857142858, places=12)
                self.assertEqual(e.dxf.text_alignment_type, 2)

            self.assertEqual(doc.dimstyles.get("seikentsukaiNB").dxf.dimtxsty, "JJB_TXT")

    def test_export_default_without_measures_still_works(self):
        from grounding_plan_cad import build_grounding_plan_dxf

        last = _make_last(False)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "plan0.dxf"
            build_grounding_plan_dxf(last, out)
            doc = ezdxf.readfile(str(out))
            msp = doc.modelspace()
            self.assertEqual(len(msp.query("MULTILEADER")), 2)   # 垂直接地极 + 检查井
            names = Counter(e.dxf.name for e in msp.query("INSERT"))
            self.assertEqual(names["离子接地极"], 1)   # 只有图例
            self.assertEqual(names["接地深井"], 1)     # 只有图例
            self.assertEqual(names["垂直接地极"], 97)  # 96 + 图例


if __name__ == "__main__":
    unittest.main()
