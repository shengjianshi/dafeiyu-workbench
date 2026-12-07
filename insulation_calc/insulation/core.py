# -*- coding: utf-8 -*-
"""设备绝缘水平 + 海拔修正的核心计算。

设计目标与净距模块一致：纯标准库、无第三方依赖，可直接被 PyQt 界面 import。

数据全部来自 `tables.LEVELS`（当前为空，等主人提供）；本模块只负责：
  * 标称电压 → 设备最高电压 Um
  * 外绝缘的海拔修正
  * 把结果整理成表格

海拔修正口径（**待主人确认**，先按与净距模块一致的口径实现）：
  海拔 ≤ 1000m 不修正；> 1000m 时外绝缘耐受电压每升高 100m 提高 1%，
  按 5kV 步长向上取整（不低估）。
  注：GB 311.1-2012 本身走 GB/T 16927.1 的大气校正因子，与"1%/100m"是两套口径，
  真要按国标走，改 RATE_PER_100M / _factor() 一处即可。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from . import tables as T

__all__ = [
    "Item",
    "LevelResult",
    "compute",
    "supported_voltages",
    "um_of",
    "correct_kv",
    "check",
]

ALTITUDE_THRESHOLD = 1000        # m
RATE_PER_100M = 0.01             # 每 100m 提高 1%
ROUND_STEP_KV = 5.0              # 修正值向上取整步长（kV）
MAX_ALTITUDE = 6000


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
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
    if value == int(value):
        return str(int(value))
    return str(value)


def _label(voltage: str) -> str:
    return f"{voltage}kV"


def um_of(voltage) -> float:
    """标称电压 → 设备最高电压 Um（kV）。"""
    key = _normalize(voltage)
    if key not in T.UM_KV:
        raise ValueError(f"{key}kV 没有对应的设备最高电压（支持："
                         f"{'、'.join(supported_voltages())}）")
    return T.UM_KV[key]


def correct_kv(base_kv: Optional[float], altitude_m: int,
               external: bool = True) -> Optional[float]:
    """单个耐受电压的海拔修正。内绝缘不修正，空值原样返回。"""
    if base_kv is None:
        return None
    if not external or altitude_m <= ALTITUDE_THRESHOLD:
        return float(base_kv)
    factor = 1.0 + RATE_PER_100M * (altitude_m - ALTITUDE_THRESHOLD) / 100.0
    raw = base_kv * factor
    return _ceil_to(raw, ROUND_STEP_KV)


def _ceil_to(value: float, step: float) -> float:
    """向上取整到 step 的整数倍，压掉浮点尾差。"""
    if value <= 0:
        return 0.0
    return float(math.ceil(round(value / step, 9)) * step)


# ---------------------------------------------------------------------------
# 结果数据结构
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Item:
    """修正后的一行。"""

    key: str
    device: str
    insulation: str
    pf_base: Optional[float]
    li_base: Optional[float]
    si_base: Optional[float]
    pf_kv: Optional[float]
    li_kv: Optional[float]
    si_kv: Optional[float]
    external: bool
    note: str
    basis: str

    @property
    def row_key(self) -> str:
        return self.key


@dataclass
class LevelResult:
    voltage_kv: float
    voltage_label: str
    um_kv: float
    altitude_m: int
    indoor: bool
    standard: str
    items: List[Item] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    # -- 展示 ---------------------------------------------------------------
    @property
    def place_cn(self) -> str:
        return "户内" if self.indoor else "户外"

    @property
    def title(self) -> str:
        return (f"{self.voltage_label}（Um={self.um_kv:g}kV）{self.place_cn}"
                f"设备绝缘水平（{self.standard}）")

    @property
    def headers(self) -> Tuple[str, ...]:
        return ("设备类型", "绝缘部位", "工频耐受(kV)",
                "雷电冲击(kV)", "操作冲击(kV)", "依据")

    def matrix(self) -> List[List[str]]:
        """含表头的二维表，给 QTableWidget / CSV 用。"""
        rows: List[List[str]] = [list(self.headers)]
        for it in self.items:
            rows.append([
                it.device,
                it.insulation,
                _fmt(it.pf_kv),
                _fmt(it.li_kv),
                _fmt(it.si_kv),
                it.basis or it.note,
            ])
        return rows

    @property
    def has_data(self) -> bool:
        return bool(self.items)


def _fmt(value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{value:g}"


# ---------------------------------------------------------------------------
# 主计算
# ---------------------------------------------------------------------------
def supported_voltages() -> List[str]:
    """按电压数值升序返回支持的等级。"""
    return sorted(T.UM_KV, key=lambda v: float(v))


def compute(voltage, altitude_m: int = 1000, indoor: bool = False) -> LevelResult:
    """算一个电压等级、一个场所下的设备绝缘水平表。

    数据缺失时不编造：返回空表 + warnings，由界面明示"待录入"。
    """
    key = _normalize(voltage)
    um = um_of(key)
    if not isinstance(altitude_m, int):
        altitude_m = int(altitude_m)
    if altitude_m < 0 or altitude_m > MAX_ALTITUDE:
        raise ValueError(f"海拔应在 0~{MAX_ALTITUDE}m，收到 {altitude_m}")

    result = LevelResult(
        voltage_kv=float(key),
        voltage_label=_label(key),
        um_kv=um,
        altitude_m=altitude_m,
        indoor=indoor,
        standard=T.STANDARD,
    )

    source = T.LEVELS.get(key, [])
    if not source:
        result.warnings.append(
            f"{result.voltage_label} 的绝缘水平数据尚未录入（等主人给表样），本表为空。")
        result.notes.append(
            f"{T.STANDARD} · Um={um:g}kV · {result.place_cn}")
        return result

    for row in source:
        result.items.append(Item(
            key=row.key,
            device=row.device,
            insulation=row.insulation,
            pf_base=row.pf_kv,
            li_base=row.li_kv,
            si_base=row.si_kv,
            pf_kv=correct_kv(row.pf_kv, altitude_m, row.external),
            li_kv=correct_kv(row.li_kv, altitude_m, row.external),
            si_kv=correct_kv(row.si_kv, altitude_m, row.external),
            external=row.external,
            note=row.note,
            basis=row.basis,
        ))

    if altitude_m > ALTITUDE_THRESHOLD:
        result.notes.append(
            f"海拔 {altitude_m}m > 1000m：外绝缘按每升高 100m 提高 1% 修正，"
            f"并向上取整到 {ROUND_STEP_KV:g}kV；内绝缘不修正。")
    else:
        result.notes.append(f"海拔 {altitude_m}m ≤ 1000m，取基准值。")

    result.notes.append(
        f"范围 I（≤220kV）只给工频 + 雷电冲击；范围 II（≥330kV）以操作冲击为主。")

    return result


def check() -> List[str]:
    """数据自检，转发到 tables.check_levels()。"""
    return T.check_levels()
