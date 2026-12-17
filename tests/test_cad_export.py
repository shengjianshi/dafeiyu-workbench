# -*- coding: utf-8 -*-
"""公用 CAD 导出模块 cad_export 的自测。"""
import os
import tempfile
import unittest

import cad_export
from cad_export import (
    COLOR_BYLAYER,
    HEADER_H,
    ROW_H,
    STYLE_BIGFONT,
    STYLE_FONT,
    STYLE_NAME,
    TEXT_W_FACTOR,
    CadTable,
    build_dxf,
    build_dxf_from_primitives,
    copy_dxf_bytes_to_clipboard,
    layout_tables,
    native_clipboard_blob,
    write_dxf,
)


class TestCadExportCommon(unittest.TestCase):
    def test_shared_engineering_style_constants(self):
        self.assertEqual(STYLE_NAME, "JJB_TXT")
        self.assertEqual(STYLE_FONT, "gbenor.shx")
        self.assertEqual(STYLE_BIGFONT, "gbcbig.shx")
        self.assertEqual(TEXT_W_FACTOR, 1.0)
        self.assertEqual(COLOR_BYLAYER, 256)
        self.assertEqual((HEADER_H, ROW_H), (800.0, 600.0))

    def test_generic_table_to_dxf(self):
        tables = [CadTable(
            title="某表标题",
            headers=[("A",), ("B",)],
            rows=[("第一行", ["1", "2"]), ("第二行", ["3", "/"])],
            corner_top="项目(mm)", corner_bottom="分项",
        )]
        text = build_dxf(tables).decode("gbk")
        self.assertIn("某表标题", text)
        self.assertIn("第一行", text)
        self.assertIn("项目(mm)", text)
        self.assertIn("分项", text)
        self.assertIn("JJB_TXT", text)
        self.assertIn("gbenor.shx", text)
        self.assertIn("gbcbig.shx", text)
        # 颜色全部 ByLayer
        entities = text.split("ENTITIES", 1)[1]
        self.assertIn("\r\n62\r\n256\r\n", entities)
        self.assertNotIn("\r\n62\r\n1\r\n", entities)
        self.assertNotIn("\r\n62\r\n7\r\n", entities)
        # 表头 800 高、数据行 600 高：3 条横线 y=-750/-1550/-2150
        self.assertIn("\r\n20\r\n-1550.0000\r\n", text)
        self.assertIn("\r\n20\r\n-2150.0000\r\n", text)

    def test_dxf_from_primitives(self):
        lines = [(0.0, 0.0, 100.0, 0.0)]
        texts = [(10.0, 20.0, 30.0, "文字A", 1, "l"),
                 (50.0, 20.0, 30.0, "文字B", 1, "tc")]
        data = build_dxf_from_primitives(lines, texts)
        text = data.decode("gbk")
        self.assertIn("文字A", text)
        self.assertIn("文字B", text)
        self.assertEqual(text.count("\r\nLINE\r\n"), 1)
        self.assertEqual(text.count("\r\nTEXT\r\n"), 2)

    def test_layout_tables_and_write(self):
        tables = [CadTable(title="T", headers=[("X",)],
                           rows=[("r", ["v"])])]
        lines, texts = layout_tables(tables)
        self.assertGreater(len(lines), 5)
        self.assertTrue(any(t[3] == "T" for t in texts))
        with tempfile.TemporaryDirectory() as folder:
            p = write_dxf(tables, path=os.path.join(folder, "a.dxf"))
            self.assertEqual(p.read_bytes(), build_dxf(tables))

    def test_clipboard_blob_structure(self):
        p = r"C:\Temp\FatFishWorkbench\cad_export_test.dxf"
        blob = native_clipboard_blob(p)
        self.assertEqual(len(blob), 1120)
        self.assertEqual(blob[0:520].decode("utf-16-le").rstrip("\x00"), p)
        self.assertEqual(blob[520:1040].decode("utf-16-le").rstrip("\x00"), p)
        self.assertEqual(blob[1040:1046].decode("utf-16-le"), "R15")

    def test_module_exports_clipboard_entry(self):
        self.assertTrue(callable(copy_dxf_bytes_to_clipboard))
        self.assertEqual(cad_export.ACAD_CLIP_FORMAT, "AutoCAD.r22")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestBaseDwgStyles(unittest.TestCase):
    """从 base.dwg 搬来的三样样式：文字一律换成 JJB_TXT。"""

    def test_seikentsukai_dimstyle_text_style_is_standard(self):
        ds = cad_export.SEIKENTSUKAI_DIMSTYLE
        self.assertEqual(cad_export.SEIKENTSUKAI_NAME, "seikentsukaiNB")
        self.assertEqual(ds["dimtxsty"], "JJB_TXT")
        self.assertEqual(ds["dimscale"], 100.0)
        self.assertEqual(ds["dimasz"], 1.5)
        self.assertEqual(ds["dimtxt"], 3.0)
        self.assertEqual(ds["dimclrd"], 3)

    def test_seikentsukai_mleaderstyle_text_style_is_standard(self):
        ms = cad_export.SEIKENTSUKAI_MLEADERSTYLE
        self.assertEqual(ms["text_style"], "JJB_TXT")
        self.assertEqual(ms["char_height"], 350.0)
        self.assertEqual(ms["leader_type"], 1)
        self.assertEqual(ms["text_alignment_type"], 2)   # 文字居中（按主人粘进的 mleader）
        self.assertEqual(ms["text_color"], -1073741824)  # ByBlock

    def test_ground_linetype_definition_text_style_is_standard(self):
        lt = cad_export.GROUND_LINETYPE
        self.assertEqual(lt["name"], "接地线")
        total = sum(abs(e["length"]) for e in lt["elements"])
        self.assertEqual(total, 1460.0)
        self.assertEqual(lt["length"], 1460.0)
        for e in lt["elements"]:
            if "text" in e:
                self.assertEqual(e["text"], "/")
                self.assertEqual(e["text_style"], "JJB_TXT")
                self.assertEqual(e["scale"], 200.0)