# -*- coding: utf-8 -*-
"""设备绝缘水平（Q/GDW 13001—2025）核心：按电压等级 + 海拔段查表。

数据全部在 `tables.py`，本模块只做三件事：
  1. 按电压等级取「内绝缘」（表 3/4/5 额定值，与海拔无关）
  2. 按海拔段取「外绝缘」（附录 D 表 D.1/D.2）
  3. 把 8 列原始数据映射成展示用的 4 列 / 5 列

无数据一律给 "×"：
  * 该海拔段在导则里不存在（如 500kV 的 4500-5000 段）
  * 或该段整行都是 "—"（超出该电压等级的海拔上限）
个别 "—"（如 220kV 操作冲击只有变压器有值）按规范原样保留。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import tables as T

__all__ = [
    "Row",
    "LevelResult",
    "compute",
    "bands",
    "band_label",
    "supported_voltages",
    "um_of",
    "check",
]

NO_DATA = "×"
DASH = "—"

KIND_ORDER = ("雷电", "工频", "操作")
PART_ORDER = ("内绝缘", "外绝缘")


def _normalize(voltage) -> str:
    """'110kV' / '110J' / 110 / 110.0 → '110'。"""
    if isinstance(voltage, (int, float)):
        value = float(voltage)
    else:
        text = str(voltage).strip().upper()
        for suffix in ("KV", "J"):
            if text.endswith(suffix):
                text = text[: -len(suffix)].strip()
        try:
            value = float(text)
        except ValueError as exc:
            raise ValueError(f"看不懂的电压等级：{voltage!r}") from exc
    return str(int(value)) if value == int(value) else str(value)


def supported_voltages() -> List[str]:
    return sorted(T.UM_KV, key=lambda v: float(v))


def um_of(voltage) -> float:
    key = _normalize(voltage)
    if key not in T.UM_KV:
        raise ValueError(f"{key}kV 没有对应的设备最高电压（支持："
                         f"{'、'.join(supported_voltages())}）")
    return T.UM_KV[key]


def bands() -> List[str]:
    """所有可选海拔段，含 ≤1000m 的 base。"""
    return ["base"] + list(T.BANDS)


def band_label(band: str) -> str:
    if band not in T.BAND_LABELS:
        raise ValueError(f"没有这个海拔段：{band}")
    return T.BAND_LABELS[band]


# ---------------------------------------------------------------------------
# 结果
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Row:
    """一行：电压类型 + 绝缘部位 + 各设备列的值。"""

    kind: str
    part: str
    values: List[str]


@dataclass
class LevelResult:
    voltage_kv: str
    um_kv: float
    band: str
    columns: List[str]
    rows: List[Row] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    @property
    def band_label(self) -> str:
        return T.BAND_LABELS[self.band]

    @property
    def title(self) -> str:
        return (f"{self.voltage_kv}kV（Um={self.um_kv:g}kV）设备绝缘水平"
                f"（{self.band_label}）")

    @property
    def headers(self) -> List[str]:
        return ["电压类型", "绝缘部位"] + list(self.columns)

    def matrix(self) -> List[List[str]]:
        rows: List[List[str]] = [list(self.headers)]
        for row in self.rows:
            rows.append([row.kind, row.part] + list(row.values))
        return rows

    @property
    def has_data(self) -> bool:
        return any(value != NO_DATA for row in self.rows for value in row.values)


# ---------------------------------------------------------------------------
# 取数
# ---------------------------------------------------------------------------
def _columns(voltage: str, expanded: bool = False) -> List[str]:
    """expanded=True 时全部用 5 列（开关设备、互感器分开）。"""
    if expanded:
        return list(T.COLUMNS_5)
    return list(T.COLUMNS_5 if voltage in T.SPLIT_COLUMNS else T.COLUMNS_4)


def _column_map(voltage: str, expanded: bool = False) -> List[int]:
    if expanded:
        return list(T.COLUMN_MAP_5)
    return list(T.COLUMN_MAP_5 if voltage in T.SPLIT_COLUMNS else T.COLUMN_MAP_4)


def _blank(values: Optional[List[str]]) -> bool:
    return values is None or all(v in (DASH, "", NO_DATA) for v in values)


def _values(voltage: str, kind: str, part: str, band: str,
            expanded: bool = False) -> List[str]:
    count = len(_columns(voltage, expanded))
    inner = T.INNER.get(voltage, {}).get(kind)
    if inner is None:
        return [NO_DATA] * count

    if part == "内绝缘" or band == "base":
        # ≤1000m 时外绝缘也等于额定值（附录 D 从 1000m 以上才开始给）
        raw: Optional[List[str]] = inner
    else:
        raw = T.OUTER.get(voltage, {}).get(kind, {}).get(band)

    if _blank(raw):
        return [NO_DATA] * count
    return [raw[i] for i in _column_map(voltage, expanded)]


# ---------------------------------------------------------------------------
# 主计算
# ---------------------------------------------------------------------------
def compute(voltage, band: str = "base", expanded: bool = False) -> LevelResult:
    """算一个电压等级、一个海拔段的设备绝缘水平表。

    expanded=True：全部拆成 5 列（开关设备 / 互感器分开），
    相当于把「高压电器」这 6 类里的合并项展开。
    """
    key = _normalize(voltage)
    um = um_of(key)
    if band not in T.BAND_LABELS:
        raise ValueError(f"没有这个海拔段：{band}")

    result = LevelResult(voltage_kv=key, um_kv=um, band=band,
                         columns=_columns(key, expanded))

    for kind in KIND_ORDER:
        if kind not in T.INNER.get(key, {}):
            continue
        for part in PART_ORDER:
            result.rows.append(
                Row(kind, part, _values(key, kind, part, band, expanded)))

    if band == "base":
        result.notes.append("≤1000m：内、外绝缘均取表 3/表 4/表 5 额定值。")
    else:
        result.notes.append("内绝缘取表 3/表 4/表 5 额定值（不随海拔修正）；"
                            "外绝缘取附录 D 修正值。")
    if band == "1000-1500":
        result.notes.append(
            "提示：4.1 条规定 1000～2000m 宜统一按 2000m 选取；"
            "本段是附录 D 细分的 1000＜H≤1500，仅供试验电压参考。")
    if not result.has_data:
        result.notes.append("该电压等级在此海拔段无数据（超出导则海拔上限）。")
    result.notes.append(f"数据依据：{T.STANDARD}。")
    return result


def check() -> List[str]:
    """数据自检：每个电压等级的内绝缘、外绝缘段是否齐全。"""
    problems: List[str] = []
    for voltage in supported_voltages():
        inner = T.INNER.get(voltage)
        if not inner:
            problems.append(f"{voltage}kV 缺内绝缘数据")
            continue
        for kind, values in inner.items():
            if len(values) != len(T.DEVICES):
                problems.append(f"{voltage}kV {kind} 内绝缘列数 {len(values)}")
        for kind in ("工频", "雷电"):
            if kind not in inner:
                problems.append(f"{voltage}kV 缺 {kind} 内绝缘")
        outer = T.OUTER.get(voltage, {})
        for kind in inner:
            bands_of_kind = outer.get(kind, {})
            if not bands_of_kind:
                problems.append(f"{voltage}kV {kind} 缺外绝缘数据")
            for band, values in bands_of_kind.items():
                if len(values) != len(T.DEVICES):
                    problems.append(f"{voltage}kV {kind} {band} 列数 {len(values)}")
    return problems
