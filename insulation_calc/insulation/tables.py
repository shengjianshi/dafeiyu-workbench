# -*- coding: utf-8 -*-
"""设备绝缘水平原始数据（GB 311.1-2012《绝缘配合 第 1 部分》）。

⚠ 数据状态：**空表**。

`LEVELS` 里的数值必须逐条对着规范原文录入，不凭记忆、不凭二手资料。
主人给了表样与数据后，只改本文件即可，core/页面都不用动。

录入格式（一行 = 一个"设备类型 + 绝缘部位"）：

    LevelRow(
        key="110-T1",             # 程序内唯一编号，建议 "<电压>-<短名><序号>"
        device="主变压器",         # 行标题
        insulation="内绝缘",       # 内绝缘 / 外绝缘（干试）/ 外绝缘（湿试）/ 母线支柱绝缘子
        pf_kv=200,                # 额定短时工频耐受电压（kV，有效值）
        li_kv=480,                # 额定雷电冲击耐受电压（kV，峰值）
        si_kv=None,               # 额定操作冲击耐受电压（kV，峰值），范围 II（330kV+）才有
        external=False,           # 是否外绝缘：只有外绝缘做海拔修正
        note="",                  # 表注
        basis="GB 311.1-2012 表 2",
    )

范围 I（Um ≤ 252kV，即 220kV 及以下）只有工频 + 雷电冲击；
范围 II（Um > 252kV，即 330kV 及以上）由操作冲击 + 雷电冲击确定。

下面这些 `None` 一行都不启用，只作为录入格式的参照。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

# 规范与表号：表 2 = 范围 I，表 3 = 范围 II
STANDARD = "GB 311.1-2012"

# 标称电压（kV）→ 设备最高电压 Um（kV）
# 标准值取自 GB 156 / GB 311.1-2012，与净距模块的电压记号保持一致。
UM_KV: Dict[str, float] = {
    "3": 3.6,
    "6": 7.2,
    "10": 12.0,
    "15": 17.5,
    "20": 24.0,
    "35": 40.5,
    "66": 72.5,
    "110": 126.0,
    "220": 252.0,
    "330": 363.0,
    "500": 550.0,
    "750": 800.0,
    "1000": 1100.0,
}

# 范围 II 的起点（这台电压及以上由操作冲击决定绝缘水平）
RANGE_II_FROM = 330.0


@dataclass(frozen=True)
class LevelRow:
    """规范表里的一行：某设备、某绝缘部位的一组额定耐受电压。"""

    key: str
    device: str
    insulation: str
    pf_kv: float = None            # 工频（kV, rms）
    li_kv: float = None            # 雷电冲击（kV, peak）
    si_kv: float = None            # 操作冲击（kV, peak）
    external: bool = True          # 外绝缘才随海拔修正
    note: str = ""
    basis: str = ""


# ---------------------------------------------------------------------------
# 正式数据表（等主人提供，填在这里）
# ---------------------------------------------------------------------------
# {电压等级: [LevelRow, ...]}，键用 "110" 这种字符串，与 UM_KV 一致。
LEVELS: Dict[str, List[LevelRow]] = {}

# 录入参照（不要启用）：
#     "110": [
#         LevelRow("110-T1", "主变压器", "内绝缘", pf_kv=200, li_kv=480,
#                  external=False, basis="GB 311.1-2012 表 2"),
#         LevelRow("110-T2", "主变压器", "外绝缘（湿试）", pf_kv=200, li_kv=450,
#                  external=True, basis="GB 311.1-2012 表 2"),
#     ],


def check_levels() -> List[str]:
    """自检：录入后跑一遍，返回问题清单（空 = 干净）。

    只检查结构性问题，不替你核对数值对不对。
    """
    problems: List[str] = []
    seen = set()
    for voltage, rows in LEVELS.items():
        if voltage not in UM_KV:
            problems.append(f"{voltage}kV 不在 UM_KV 里，Um 查不到")
        if not rows:
            problems.append(f"{voltage}kV 没有任何行")
        for row in rows:
            if row.key in seen:
                problems.append(f"编号重复：{row.key}")
            seen.add(row.key)
            if row.si_kv is not None and float(voltage) < RANGE_II_FROM:
                problems.append(
                    f"{row.key}：{voltage}kV 属范围 I，不该有操作冲击值")
            if row.li_kv is None:
                problems.append(f"{row.key}：缺雷电冲击耐受电压")
            if row.pf_kv is None and row.si_kv is None:
                problems.append(f"{row.key}：工频与操作冲击都为空")
    return problems
