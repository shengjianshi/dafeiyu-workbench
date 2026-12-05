# -*- coding: utf-8 -*-
"""最小安全净距 + 海拔修正的核心计算。

设计目标：纯标准库、无第三方依赖，可直接被 PyQt 界面 import 调用。

口径（与主人确认）：
  * 0.4kV ~ 20kV：GB 50053-2013 第 4.2.1 条 表 4.2.1，
                   海拔修正按其注 1：A 值每升高 100m 增大 1%，B、C 值加上 A 的修正值。
  * 35kV ~ 500kV：DL/T 5352-2018 表 5.1.2-1（屋外）/ 表 5.1.4（屋内）取基准值，
                   海拔 >1000m 时 A 值按附录 A 表 A.0.1 分级查取；
                   H > 4000m（500J 为 2500m）时，用表 A.0.1 数据指数拟合外推。
                   B、C、D、E 值按第 5.1 节的换算关系由修正后的 A 值推算。

坐标约定：所有净距单位 mm，海拔单位 m。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import List, Optional, Tuple

from . import tables as T

__all__ = [
    "Item",
    "Result",
    "compute",
    "compute_outdoor",
    "compute_indoor",
    "supported_voltages",
    "explain",
]

# 默认向上取整步长（mm）。比例放大的值按此步长向上取整，保证不低估。
DEFAULT_ROUND_TO = 5
# 允许的最大海拔（m），超过则报错，避免无意义的远距离外推
DEFAULT_MAX_ALTITUDE = 6000

_DLT = "DL/T 5352-2018"
_GB = "GB 50053-2013"


# ---------------------------------------------------------------------------
# 结果数据结构
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Item:
    """一行净距结果。

    key 是程序内唯一编号（GB 表里"B"出现两次、"C"与"至地面"并行，必须有 key）。
    symbol 是规范原表印的符号，供界面照抄。
    """

    key: str              # 唯一编号：A1/A2/B1/B2/C/C0/D/E …
    symbol: str           # 规范原表符号：A/B/C/— …
    scope: str            # 适用范围（用于界面第二列）
    base_mm: float        # 1000m 及以下的基准值
    value_mm: float       # 修正后的取值
    basis: str            # 依据条款 / 推算方式

    @property
    def delta_mm(self) -> float:
        return round(self.value_mm - self.base_mm, 1)


@dataclass
class Result:
    voltage_kv: float
    voltage_label: str
    altitude_m: int
    location: str                 # "outdoor" / "indoor"
    standard: str
    a_base_mm: float
    a_mm: float                   # 修正后的 A1
    ratio: float
    mode: str                     # "table" / "linear" / "extrapolated"
    k_exp: Optional[float]
    items: List[Item]
    warnings: List[str] = field(default_factory=list)
    data_notes: List[str] = field(default_factory=list)
    scheme: str = "dlt"           # "dlt"（A1/A2/B1/B2/C/D）或 "gb"（GB 50053 原行项目）

    @property
    def title(self) -> str:
        """这张表在界面上该叫什么。"""
        if self.scheme == "gb":
            return (f"{self.voltage_label} {self.location_cn} 最小电气安全净距"
                    "（GB 50053-2013 表 4.2.1）")
        return (f"{self.voltage_label} {self.location_cn} 最小安全净距"
                "（DL/T 5352-2018）")

    @property
    def headers(self) -> Tuple[str, ...]:
        """列标题，对应 rows() 的后 5 项；rows() 第 0 项 key 是程序用编号，不上界面。"""
        return ("符号", "适用范围", "基准(mm)", "修正后(mm)", "依据")

    @property
    def is_low_voltage(self) -> bool:
        """是否为 0.4kV 那张独立的表。"""
        return self.scheme == "gb"

    @property
    def a_correction_mm(self) -> float:
        return round(self.a_mm - self.a_base_mm, 1)

    def get(self, key: str) -> Optional[Item]:
        for it in self.items:
            if it.key == key:
                return it
        return None

    def value(self, key: str) -> Optional[float]:
        it = self.get(key)
        return None if it is None else it.value_mm

    def rows(self) -> List[Tuple[str, str, str, float, float, str]]:
        """给 QTableWidget / 命令行用的表格行：编号、符号、适用范围、基准、修正后、依据。"""
        return [
            (it.key, it.symbol, it.scope, it.base_mm, it.value_mm, it.basis)
            for it in self.items
        ]

    def __str__(self) -> str:
        head = (
            f"{self.voltage_label}  {self.location_cn}  海拔 {self.altitude_m}m  "
            f"[{self.standard}]  A1: {self.a_base_mm:g} → {self.a_mm:g} mm"
        )
        lines = [head]
        for key, sym, scope, base, val, basis in self.rows():
            lines.append(f"  {key:<3} {val:>7.0f} mm  (基准 {base:>6.0f})  {scope}")
        for w in self.warnings:
            lines.append(f"  ! {w}")
        return "\n".join(lines)

    @property
    def location_cn(self) -> str:
        return "屋外" if self.location == "outdoor" else "屋内"


# ---------------------------------------------------------------------------
# 电压等级解析
# ---------------------------------------------------------------------------
# 110kV 同时有 J / 非 J 两列，必须显式写 "110J"；其余高压默认直接接地
_J_DEFAULT = {220.0, 330.0, 500.0, 750.0}


def _parse_voltage(voltage, grounding: Optional[str]):
    """返回 (标称电压 kV, 接地方式 'J'/'N', 显示标签)。"""
    label = str(voltage).strip()
    v_text = label
    g: Optional[str] = None

    if label.upper().endswith("J"):
        g = "J"
        v_text = label[:-1].strip()

    try:
        v = float(v_text)
    except ValueError:
        raise ValueError(
            f"无法识别的电压等级 {voltage!r}；支持 0.4/3/6/10/15/20/35/66/110/220/330/500 kV，"
            "可直接写 '110J' 表示中性点直接接地"
        )

    if grounding is not None:
        g = grounding.upper()
        if g not in ("J", "N"):
            raise ValueError("grounding 只能是 'J'（中性点直接接地）或 'N'（非有效接地）")
    if g is None:
        g = "J" if v in _J_DEFAULT else "N"

    shown = f"{v:g}kV" + ("(J)" if g == "J" and v < 750 else "")
    return v, g, shown


_OUT_COL = {
    (3.0, "N"): "3~10", (6.0, "N"): "3~10", (10.0, "N"): "3~10",
    (15.0, "N"): "15~20", (20.0, "N"): "15~20",
    (35.0, "N"): "35",
    (66.0, "N"): "66",
    (110.0, "J"): "110J", (110.0, "N"): "110",
    (220.0, "J"): "220J",
    (330.0, "J"): "330J",
    (500.0, "J"): "500J",
}

_IN_COL = {
    (3.0, "N"): "3", (6.0, "N"): "6", (10.0, "N"): "10",
    (15.0, "N"): "15", (20.0, "N"): "20",
    (35.0, "N"): "35",
    (66.0, "N"): "66",
    (110.0, "J"): "110J",
    (220.0, "J"): "220J",
}

_GB_COL = {0.4: "0.4", 3.0: "3", 6.0: "6", 10.0: "10", 15.0: "15", 20.0: "20"}


def supported_voltages(location: str = "outdoor", scheme: str = "dlt") -> List[str]:
    """可用电压等级列表（给界面下拉框用）。

    scheme="dlt" 是 3~500kV 那张主表；scheme="gb" 只有 0.4kV（单独一张表）。
    """
    if scheme.lower() == "gb":
        return ["0.4"]
    if location == "outdoor":
        return ["3", "6", "10", "15", "20", "35", "66", "110J", "110", "220J",
                "330J", "500J", "750"]
    return ["3", "6", "10", "15", "20", "35", "66", "110J", "220J"]


def _ceil_to(x: float, step: int) -> int:
    """向上取整到 step 的整数倍（step<=0 时取整到 1mm）。"""
    if step and step > 0:
        return int(math.ceil(x / step - 1e-9) * step)
    return int(math.ceil(x - 1e-9))


# ---------------------------------------------------------------------------
# 表 A.0.1 查表与指数拟合
# ---------------------------------------------------------------------------
def _lookup_a1(col: str, altitude_m: float) -> Optional[int]:
    """按海拔档查表 A.0.1；超出该列最大档返回 None。"""
    series = T.A_TABLE[col]
    for upper, mm in series:
        if altitude_m <= upper:
            return mm
    return None


@lru_cache(maxsize=None)
def _fit_stats(col: str) -> Tuple[float, float, int, int]:
    """对表 A.0.1 的某列做指数拟合，供超出表格范围时外推。

    拟合式：A(H) = A1000 · exp(k·(H-1000))，k 由 1000m 以上全部档位最小二乘给出。
    外推时改用锚定式 A(H) = A_last · exp(k·(H-H_last))，保证与表格最后一档连续。

    返回 (k, 全表最大相对残差%, 该列最后一档海拔, 该档 A 值 mm)。
    """
    series = T.A_TABLE[col]
    base = series[0][1]
    xs, ys = [], []
    for h, mm in series[1:]:
        mm_eff = T.A_TYPO_REPLACE.get((col, h), mm)
        xs.append(h - 1000.0)
        ys.append(math.log(mm_eff / base))
    k = sum(x * y for x, y in zip(xs, ys)) / sum(x * x for x in xs)
    resid = max(
        abs(math.exp(k * x) - math.exp(y)) / math.exp(y)
        for x, y in zip(xs, ys)
    )
    last_h, last_a = series[-1]
    return k, resid * 100.0, last_h, last_a


# ---------------------------------------------------------------------------
# DL/T 5352-2018 分支
# ---------------------------------------------------------------------------
def _dlt_items(
    out_col: str,
    a_mm: int,
    ratio: float,
    round_to: int,
    warnings: List[str],
    a_basis: str = "表5.1.2-1 + 附录A",
    a2_mm: Optional[int] = None,
) -> List[Item]:
    b = T.OUTDOOR[out_col]
    scale = ratio != 1.0
    if a2_mm is not None:
        a2 = a2_mm
        a2_basis = "Q/GDW 13001-2025 表6/表7（相间）"
    elif b["A2"] == b["A1"]:
        # 基准 A2 = A1 时（如 35/66kV）修正后也应完全相等，不能因取整差几毫米
        a2 = a_mm
        a2_basis = "按 A1 的同一比例递增（图 A.0.1 注），向上取整"
    else:
        a2 = _ceil_to(b["A2"] * ratio, round_to) if scale else b["A2"]
        a2_basis = "按 A1 的同一比例递增（图 A.0.1 注），向上取整"

    c_off, d_off = T.OUTDOOR_CD_OFFSET_EXCEPTION.get(out_col, (0, 0))
    if out_col in T.OUTDOOR_C_FIXED:
        c_val = T.OUTDOOR_C_FIXED[out_col]
        c_basis = "表5.1.2-1 注②：500kV 的 C 值由地面静电感应场强确定，不随海拔修正"
        c_base = c_val
    else:
        c_base = max(b["A1"] + 2500 + c_off, T.C_FLOOR)
        c_val = max(a_mm + 2500 + c_off, T.C_FLOOR)
        c_basis = "C = A1 + 2300 + 200，且不小于 2500"
    d_base = b["A1"] + 2000 + d_off
    d_val = a_mm + 2000 + d_off

    if out_col in T.OUTDOOR_CD_OFFSET_EXCEPTION:
        warnings.append(
            "66kV 的 C、D 值在原表中比 C=A1+2500、D=A1+2000 小 50mm，本程序沿用该偏移"
            "（C=A1+2450、D=A1+1950），以便与 1000m 档的表值连续。"
        )
    if out_col in T.OUTDOOR_C_FIXED:
        warnings.append("500J 的 C 值固定为 7500mm（场强控制），不参与海拔修正。")

    return [
        Item("A1", "A1", "带电部分至接地部分之间", b["A1"], a_mm, a_basis),
        Item("A2", "A2", "不同相的带电部分之间（含断路器/隔离开关断口两侧）",
             b["A2"], a2, a2_basis),
        Item("B1", "B1", "设备运输外廓、交叉检修、栅状遮栏至带电部分", b["B1"],
             a_mm + 750, "B1 = A1 + 750"),
        Item("B2", "B2", "网状遮栏至带电部分", b["B2"], a_mm + 100, "B2 = A1 + 70 + 30"),
        Item("C", "C", "无遮栏裸导体至地面，或至建筑物、构筑物顶部", c_base,
             c_val, c_basis),
        Item("D", "D", "平行不同时检修的带电部分，或至建筑物边沿", d_base,
             d_val, "D = A1 + 1800 + 200"),
    ]


def _dlt_indoor_items(
    in_col: str,
    ratio: float,
    round_to: int,
    outdoor_c: float,
    warnings: List[str],
    a_basis: str = "表5.1.4 + 附录A（按比例递增）",
) -> List[Item]:
    b = T.INDOOR[in_col]
    scale = ratio != 1.0
    a1 = _ceil_to(b["A1"] * ratio, round_to) if scale else b["A1"]
    a2 = a1 if b["A2"] == b["A1"] else (
        _ceil_to(b["A2"] * ratio, round_to) if scale else b["A2"])

    # C 不低于 2500（表 5.1.4 中 3~20kV 的 C 印为 2500，是人员举手高度要求）
    c_val = _ceil_to(max(a1 + 2300, T.C_FLOOR), round_to)
    c_basis = "C = A1 + 2300，且不小于 2500"
    e_val = max(b["E"], outdoor_c)
    if e_val != b["E"]:
        warnings.append(
            f"E 值按表 5.1.4 注 3 取 max(屋内基准 {b['E']:g}, 屋外 C 值 {outdoor_c:g}) = {e_val:g} mm。"
        )

    return [
        Item("A1", "A1", "带电部分至接地部分之间", b["A1"], a1, a_basis),
        Item("A2", "A2", "不同相的带电部分之间（含断口两侧引线）", b["A2"], a2,
             "按 A1 的同一比例递增（图 A.0.1 注），向上取整"),
        Item("B1", "B1", "栅状遮栏至带电部分、交叉检修无遮栏带电部分", b["B1"],
             a1 + 750, "B1 = A1 + 750"),
        Item("B2", "B2", "网状遮栏至带电部分", b["B2"], a1 + 100, "B2 = A1 + 100"),
        Item("C", "C", "无遮栏裸导体至地（楼）面", b["C"], c_val, c_basis),
        Item("D", "D", "平行不同时检修的无遮栏裸导体之间", b["D"], a1 + 1800,
             "D = A1 + 1800"),
        Item("E", "E", "通向屋外的出线套管至屋外通道的路面", b["E"], e_val,
             "E ≥ 表5.1.4 基准值，且 ≥ 屋外 C 值（注 3）"),
    ]


def _compute_dlt(
    voltage,
    altitude_m: int,
    indoor: bool,
    grounding: Optional[str],
    round_to: int,
    max_altitude: int,
) -> Result:
    v, g, label = _parse_voltage(voltage, grounding)
    col_map = _IN_COL if indoor else _OUT_COL
    out_col = _OUT_COL.get((v, g))
    if out_col is None:
        raise ValueError(
            f"{label} 在 DL/T 5352-2018 表 5.1.2-1 中没有对应列；"
            f"可选：{', '.join(T.OUTDOOR_ORDER)}"
        )
    in_col = col_map.get((v, g))

    warnings: List[str] = []
    a_base = T.OUTDOOR[out_col]["A1"]
    has_a_table = out_col in T.A_TABLE
    a_basis_out = ("表5.1.2-1 + 附录A" if has_a_table
                   else "表5.1.2-1；A 按 1%/100m 修正（GB 50053 表4.2.1 注1）")
    a_basis_in = ("表5.1.4 + 附录A（按比例递增）" if has_a_table
                  else "表5.1.4；按屋外 A1 的修正比例递增")

    a2_mm: Optional[int] = None
    # 6/10/20kV 从 1000m 起、其余电压从 4000m 起（阈值在 _qgdw_lookup 内部处理）
    qgdw = _qgdw_lookup(v, g, altitude_m, out_col)
    if altitude_m <= 1000:
        a_mm, mode, k_exp = a_base, "table", None
    elif qgdw is not None:
        a_mm, a2_mm, note, mode = qgdw
        k_exp = None
        a_basis_out = "Q/GDW 13001-2025 表6/表7（相对地）"
        a_basis_in = "表5.1.4；按屋外 A1 的修正比例递增"
        warnings.append(note)
    elif not has_a_table:
        # 附录 A 只覆盖 35kV~1000kV；3~20kV 在 DL/T 5352 里没有海拔修正表，
        # 沿用 GB 50053 的 1%/100m 规则（两张表在 1000m 处数值本就相同）。
        ratio_lin = 1.0 + T.GB_PERCENT_PER_100M * (altitude_m - 1000) / 100.0
        a_mm = _ceil_to(a_base * ratio_lin, round_to)
        mode, k_exp = "linear", None
        if out_col == "110":
            warnings.append(
                f"附录 A 的表 A.0.1 只有 110J 一列，{label}（中性点非直接接地）"
                "没有对应的海拔修正值；A 值暂按 GB 50053-2013 的 1%/100m 修正。"
            )
        else:
            warnings.append(
                f"附录 A 只覆盖 35kV 及以上，{label} 没有对应的海拔修正表；A 值按 "
                "GB 50053-2013 表 4.2.1 注 1 的 1%/100m 修正（该表与表 5.1.2-1 在 1000m 处"
                "同一电压的数值相同），B~D 仍按本规范 5.1 节的换算关系推算。"
            )
    else:
        a_table = _lookup_a1(out_col, altitude_m)
        if a_table is not None:
            a_mm, mode, k_exp = a_table, "table", None
        else:
            k, resid, h_last, a_last = _fit_stats(out_col)
            a_mm = _ceil_to(a_last * math.exp(k * (altitude_m - h_last)), 1)
            mode, k_exp = "extrapolated", k
            warnings.append(
                f"海拔 {altitude_m}m 超过表 A.0.1 的 {h_last}m 上限，已按指数关系外推："
                f"A(H) = {a_last}·e^({k:.4e}·(H-{h_last}))；k 取自 {1000}~{h_last}m 全表"
                f"最小二乘拟合（最大残差 {resid:.1f}%），并以表格最后一档为锚点保证连续。"
                "外推结果请设计人复核后再用于施工图。"
            )

    # 所有数值统一到 5mm 网格：A1/A2 先取整，B~D/E 再由取整后的 A1 推算
    a_mm = _ceil_to(a_mm, round_to)
    if a2_mm is not None:
        a2_mm = _ceil_to(a2_mm, round_to)

    ratio = a_mm / a_base

    if indoor:
        if in_col is None:
            raise ValueError(
                f"{label} 屋内在表 5.1.4 中没有对应列；该表只列到 220J，"
                "且 110kV、220kV 只有中性点直接接地（J）一列。"
            )
        outdoor_c = _dlt_items(out_col, a_mm, ratio, round_to, [],
                               a_basis_out, a2_mm)[4].value_mm
        items = _dlt_indoor_items(in_col, ratio, round_to, outdoor_c, warnings,
                                  a_basis_in)
        # 屋内结果对外报告的是屋内 A1（由屋外 A1 按比例推得）
        a_base_report = T.INDOOR[in_col]["A1"]
        a_mm_report = items[0].value_mm
    else:
        items = _dlt_items(out_col, a_mm, ratio, round_to, warnings,
                           a_basis_out, a2_mm)
        a_base_report, a_mm_report = a_base, a_mm

    return Result(
        voltage_kv=v,
        voltage_label=label,
        altitude_m=int(altitude_m),
        location="indoor" if indoor else "outdoor",
        standard=_DLT,
        a_base_mm=a_base_report,
        a_mm=a_mm_report,
        ratio=ratio,
        mode=mode,
        k_exp=k_exp,
        items=items,
        warnings=warnings,
        data_notes=list(T.A_DATA_NOTES),
    )


# ---------------------------------------------------------------------------
# 750kV 分支：表 5.1.2-2 基准 + 表 A.0.2-1（500m 一档）查表
# ---------------------------------------------------------------------------
def _fit_series_k(points: List[Tuple[int, float]]) -> Tuple[float, float, int, float]:
    """对 (H, 值) 序列估计 A(H) = A_last · e^(k·(H-H_last)) 的 k。

    k 用全部点相对最后一点的最小二乘，返回 (k, 最大相对残差%, 最后档海拔, 最后档值)。
    """
    base = points[0][1]
    xs = [h - 1000.0 for h, _v in points]
    ys = [math.log(v / base) for _h, v in points]
    x_last, y_last = xs[-1], ys[-1]
    den = sum((x - x_last) ** 2 for x in xs)
    k = sum((x - x_last) * (y - y_last) for x, y in zip(xs, ys)) / den
    resid = max(
        abs(math.exp(y_last + k * (x - x_last) - y)) - 1 for x, y in zip(xs, ys)
    )
    return k, resid * 100.0, points[-1][0], points[-1][1]


def _qgdw_lookup(v: float, g: str, altitude_m: int, out_col: str):
    """海拔 >4000m 时按 Q/GDW 13001-2025 表 6/表 7 取 (A1相对地, A2相间)。

    返回 (a1, a2, 说明, mode)；该电压在表里没数据则返回 None（继续用原外推）。
    """
    key = f"{v:g}" + ("J" if g == "J" else "")
    if key not in T.QGDW_COLS:
        return None
    # 6/10/20kV 从 1000m 起就用本表；其余电压只在 4000m 以上用
    floor = 1000 if key in T.QGDW_LOW else T.QGDW_MIN
    if altitude_m <= floor:
        return None
    if altitude_m <= T.QGDW_TOP:
        band = next((h for h in T.QGDW_TIERS if h >= altitude_m), T.QGDW_TOP)
        a1, a2 = T.QGDW_ARC[band][key]
        if a1 is None:
            return None
        table = "表 7" if key in ("220J", "330J") else "表 6"
        note = (
            f"海拔 {altitude_m}m：A1、A2 按 Q/GDW 13001-2025 {table} 的 {band}m 档取值"
            f"（500m 一档、取上限档）：相对地 {a1}mm、相间 {a2}mm，再向上取整到 5mm 网格。"
        )
        return a1, a2, note, "qgdw"

    # >5000m：沿用原来的指数拟合办法，锚点取 5000m 的表值，避免边界处跳变
    a1_45, a2_45 = T.QGDW_ARC[T.QGDW_HIGH][key]
    a1_50, a2_50 = T.QGDW_ARC[T.QGDW_TOP][key]
    if a1_45 is None or a1_50 is None:
        return None
    if out_col in T.A_TABLE:
        k = _fit_stats(out_col)[0]          # 原拟合：表 A.0.1 全表最小二乘
        k_source = "表 A.0.1 的拟合值"
    else:
        k = math.log(a1_50 / a1_45) / (T.QGDW_TOP - T.QGDW_HIGH)
        k_source = "表 6/表 7 相邻两档的斜率"
    a1 = _ceil_to(a1_50 * math.exp(k * (altitude_m - T.QGDW_TOP)), 1)
    a2 = _ceil_to(a2_50 * math.exp(k * (altitude_m - T.QGDW_TOP)), 1)
    note = (
        f"海拔 {altitude_m}m 超过 Q/GDW 13001-2025 表 6/表 7 的最高档 {T.QGDW_TOP}m，"
        f"按原来的指数拟合办法外推：A(H) = A({T.QGDW_TOP})·e^(k·(H-{T.QGDW_TOP}))，"
        f"k 取{k_source}，以 {T.QGDW_TOP}m 表值为锚点保证连续。"
    )
    return a1, a2, note, "extrapolated"


def _compute_750(
    altitude_m: int,
    *,
    indoor: bool,
    round_to: int,
) -> Result:
    if indoor:
        raise ValueError(
            "750kV 只有屋外配电装置：表 5.1.4（屋内）只列到 220J，"
            "表 5.1.2-2 的表名也是“750kV、1000kV 屋外配电装置”。"
        )

    warnings: List[str] = []
    tier = next((row for row in T.UHV_750_TABLE if altitude_m <= row[0]), None)

    if tier is not None:
        h_tier, a1, a1s, a2, b1, d = tier
        mode, k_exp = "table", None
        warnings.append(
            f"750kV 按表 A.0.2-1 分级查取（500m 一档，取上限档）：本次取 H≤{h_tier}m 一档。"
        )
    else:
        series = {
            "A1": [(r[0], r[1]) for r in T.UHV_750_TABLE],
            "A1s": [(r[0], r[2]) for r in T.UHV_750_TABLE],
            "A2": [(r[0], r[3]) for r in T.UHV_750_TABLE],
        }
        fitted = {key: _fit_series_k(pts) for key, pts in series.items()}
        vals = {
            key: _ceil_to(a_last * math.exp(k * (altitude_m - h_last)), 1)
            for key, (k, _resid, h_last, a_last) in fitted.items()
        }
        a1, a1s, a2 = vals["A1"], vals["A1s"], vals["A2"]
        b1, d = a1s + 750, a1s + 2000
        mode, k_exp = "extrapolated", fitted["A1s"][0]
        k_a1, resid_a1, h_last, a_last = fitted["A1"]
        warnings.append(
            f"海拔 {altitude_m}m 超过表 A.0.2-1 的 {h_last}m 上限，已按指数关系外推："
            f"A′1(H) = {a_last}·e^({k_a1:.4e}·(H-{h_last}))，A″1、A2 各自同法；"
            f"k 取自 1000~{h_last}m 全表最小二乘拟合（A′1 最大残差 {resid_a1:.1f}%），"
            "B1、B2、D 由 A″1 推算。外推结果请设计人复核。"
        )

    a1 = _ceil_to(a1, round_to)
    a1s = _ceil_to(a1s, round_to)
    a2 = _ceil_to(a2, round_to)
    b1 = a1s + 750
    d = a1s + 2000
    b2 = a1s + 100
    c = T.UHV_750_C
    base = T.UHV_750_BASE

    items = [
        Item("A1", "A1′", "带电导体（分裂导线、管形导体）至接地架构", base["A1"], a1,
             "表5.1.2-2 + 表A.0.2-1"),
        Item("A1s", "A1″", "带电设备（均压环）至接地架构", base["A1s"], a1s,
             "表5.1.2-2 + 表A.0.2-1"),
        Item("A2", "A2", "带电导体相间（分裂导线/均压环/管形导体）", base["A2"], a2,
             "表5.1.2-2 + 表A.0.2-1"),
        Item("B1", "B1", "栅状遮栏、运输外廓、交叉检修至带电导体", base["B1"], b1,
             "B1 = A″1 + 750"),
        Item("B2", "B2", "网状遮栏至带电部分", base["B2"], b2, "B2 = A″1 + 70 + 30"),
        Item("C", "C", "带电导体至地面", base["C"], c,
             "表5.1.2-2 注②：C 由地面静电感应场强确定，各海拔均取 12000"),
        Item("D", "D", "平行检修、至围墙顶部、至建筑物边缘", base["D"], d,
             "D = A″1 + 1800 + 200"),
    ]
    warnings.append("750kV 的 C 值由地面场强确定，固定 12000mm，不随海拔变化。")

    return Result(
        voltage_kv=750.0,
        voltage_label="750kV",
        altitude_m=int(altitude_m),
        location="outdoor",
        standard=_DLT,
        a_base_mm=base["A1"],
        a_mm=a1,
        ratio=a1 / base["A1"],
        mode=mode,
        k_exp=k_exp,
        items=items,
        warnings=warnings,
        data_notes=[],
    )


# ---------------------------------------------------------------------------
# GB 50053-2013 分支（0.4kV ~ 20kV）
# ---------------------------------------------------------------------------
def _compute_gb(
    voltage,
    altitude_m: int,
    indoor: bool,
    grounding: Optional[str],
    round_to: int,
    max_altitude: int,
) -> Result:
    v, g, label = _parse_voltage(voltage, grounding)
    col = _GB_COL.get(round(v, 3))
    if col is None:
        raise ValueError(
            f"{label} 不在 GB 50053-2013 表 4.2.1 范围内（≤1、3、6、10、15、20kV）"
            f"；35kV 及以上请用 DL/T 5352-2018 分支。"
        )
    idx = T.GB_COLS.index(col)

    def base_of(row) -> Optional[float]:
        seq = row["indoor"] if indoor else row["outdoor"]
        return seq[idx]

    a_row = next(r for r in T.GB_ROWS if r["key"] == "A")
    a_base = base_of(a_row)
    if a_base is None:
        raise ValueError(f"{label} 在 GB 50053-2013 表 4.2.1 中该场所无数据。")

    delta = a_base * T.GB_PERCENT_PER_100M * max(altitude_m - 1000, 0) / 100.0
    a_mm = _ceil_to(a_base + delta, round_to) if delta else a_base

    items: List[Item] = []
    for row in T.GB_ROWS:
        base = base_of(row)
        if base is None:
            continue
        if row["clamped"] and delta:
            value = _ceil_to(base + delta, round_to)
            basis = f"表4.2.1，加 A 的修正值 {delta:.1f}"
        else:
            value = base
            basis = "表4.2.1"
        items.append(Item(row["key"], row["symbol"], row["scope"], base, value, basis))

    warnings: List[str] = []
    if delta:
        warnings.append(
            f"按 GB 50053-2013 表 4.2.1 注 1：A 值每升高 100m 增大 1%，"
            f"{altitude_m}m 处 A 的修正值为 {delta:.1f}mm；B、C 值加同一修正值，"
            "未标符号的行（至地面、不同时检修、套管至户外地面）不修正。"
        )
    warnings.append(
        "0.4kV 用 GB 50053-2013 表 4.2.1 的独立行项目，不与 DL/T 5352 的 A1/A2/B1/B2/C/D 混排："
        "本表 C 指“至可拆卸栅栏”，至地（楼）面另列一行，D 指“不同时检修”的水平距离。"
    )

    return Result(
        voltage_kv=v,
        voltage_label=label,
        altitude_m=int(altitude_m),
        location="indoor" if indoor else "outdoor",
        standard=_GB,
        a_base_mm=a_base,
        a_mm=a_mm,
        ratio=a_mm / a_base,
        mode="linear",
        k_exp=None,
        items=items,
        warnings=warnings,
        data_notes=[],
        scheme="gb",
    )


# ---------------------------------------------------------------------------
# 对外接口
# ---------------------------------------------------------------------------
def compute(
    voltage,
    altitude_m,
    indoor: bool = False,
    *,
    grounding: Optional[str] = None,
    standard: str = "auto",
    round_to: int = DEFAULT_ROUND_TO,
    max_altitude: int = DEFAULT_MAX_ALTITUDE,
) -> Result:
    """计算某电压等级在某海拔下的最小安全净距。

    参数
    ----
    voltage : 3 / 6 / 10 / 15 / 20 / 35 / 66 / 110 / 220 / 330 / 500，
              也可写 "110J" 表示中性点直接接地。
              0.4kV 单独一张表（GB 50053 原行项目），自动走 gb 分支。
    altitude_m : 海拔高度（m）。≤1000m 不修正。
    indoor : True 为屋内，False 为屋外。
    grounding : 'J'（直接接地）或 'N'（非有效接地）；不传则按电压默认。
    standard : 'auto'（默认：0.4kV 走 GB 50053 独立表，3kV 以上用 DL/T 记号）、
               'dlt'（强制 DL/T 记号）、'gb'（强制 GB 50053 表 4.2.1 原行项目）。
    round_to : 比例放大值的向上取整步长（mm），默认 5。
    max_altitude : 允许的最大海拔（m），默认 6000，超过报错。
    C 值（无遮栏裸导体至地面/楼面）一律不小于 2500mm。

    返回
    ----
    Result，其中 items 为逐行净距，warnings 为需要提示设计人的事项。
    scheme 区分两套记号（"dlt" / "gb"），界面据此决定显示哪张表。
    """
    altitude_m = int(altitude_m)
    if altitude_m < -500:
        raise ValueError("海拔高度不可能是负值")
    if altitude_m > max_altitude:
        raise ValueError(
            f"海拔 {altitude_m}m 超过允许上限 {max_altitude}m，本程序不做如此远距离的外推"
        )

    v, _g, _label = _parse_voltage(voltage, grounding)
    mode_name = (standard or "auto").lower()
    if mode_name not in ("auto", "gb", "dlt"):
        raise ValueError("standard 只能是 'auto'、'gb' 或 'dlt'")

    if mode_name == "auto":
        use_gb = v <= 1
    elif mode_name == "gb":
        use_gb = True
    else:
        use_gb = False

    if use_gb:
        return _compute_gb(v, altitude_m, indoor, _g, round_to, max_altitude)
    if v >= 750:
        if v > 750:
            raise ValueError(
                "1000kV 的修正值表（表 A.0.2-2）尚未录入；目前只支持到 750kV。"
            )
        return _compute_750(altitude_m, indoor=indoor, round_to=round_to)
    return _compute_dlt(v, altitude_m, indoor, _g, round_to, max_altitude)


def compute_outdoor(voltage, altitude_m, **kw) -> Result:
    return compute(voltage, altitude_m, False, **kw)


def compute_indoor(voltage, altitude_m, **kw) -> Result:
    return compute(voltage, altitude_m, True, **kw)


def explain(result: Result) -> str:
    """把结果排成一段便于贴进说明书的文字。"""
    a_name = "A" if result.scheme == "gb" else "A1"
    lines = [
        result.title,
        f"电压等级：{result.voltage_label}    场所：{result.location_cn}    "
        f"海拔：{result.altitude_m}m",
        f"依据：{result.standard}    {a_name} 基准 {result.a_base_mm:g}mm → "
        f"修正后 {result.a_mm:g}mm（+{result.a_correction_mm:g}mm，"
        f"放大系数 {result.ratio:.4f}）",
        "",
        f"{'编号':<4}{'符号':<4}{'修正后(mm)':>12}{'基准(mm)':>12}   适用范围 / 依据",
    ]
    for key, sym, scope, base, val, basis in result.rows():
        lines.append(f"{key:<4}{sym:<4}{val:>12.0f}{base:>12.0f}   {scope}（{basis}）")
    if result.warnings:
        lines.append("")
        lines.append("提示：")
        lines.extend(f"  - {w}" for w in result.warnings)
    return "\n".join(lines)
