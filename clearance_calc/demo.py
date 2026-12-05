# -*- coding: utf-8 -*-
"""看一眼输出：`python demo.py`（不依赖任何第三方库）。"""

import sys

from clearance import build_tables, compute, explain


def show(altitude, columns, caption=""):
    print("=" * 110)
    if caption:
        print(caption)
    for table in build_tables(altitude, columns):
        print(table)
        print()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")

    show(2800, ["110J户内", "110J", "35户内", "35", "10户内", "10"],
         "① 海拔 2800m：两级表头 + E 行（110/35 与 表3.3-7 一致；10kV 已改按 Q/GDW）")

    show(3000, ["110J", "35", "35户内"],
         "② 只取部分列也可以（列会自动按 户内/户外 排好）")

    show(4500, ["35", "66", "110J", "220J", "330J"],
         "③ 海拔 4500m：超过 4000m，A1/A2 按 Q/GDW 13001-2025 表6/表7 的 500m 档")

    show(2800, ["0.4", "0.4户内"],
         "④ 0.4kV 单独一张表（GB 50053 表 4.2.1 原行项目）")

    show(3000, ["500J", "750"],
         "⑤ 750kV：表 A.0.2-1 的 500m 档，A′1 / A″1 两行")

    print("=" * 110)
    print("⑥ 单个电压的详细依据（含逐行 basis 与 warnings）")
    print(explain(compute("110J", 3000)))
