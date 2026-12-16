# -*- coding: utf-8 -*-
"""入地电流计算 → 接地设计 的数据交换接口。

「入地电流计算」页点「导出到接地设计」时调用 export_ig() 保存当前 I_G；
以后「接地设计」页做「导入入地电流」时调用 load_ig() 读回即可。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

_FILE_NAME = "grounding_design_ig.json"

GROUNDED = "有效接地"
UNGROUNDED = "非有效接地"


def grounding_type_from_levels(levels) -> str:
    """接地方式：任一电压等级 ≥110 kV → 有效接地；全部 <110 kV → 非有效接地。"""
    values = [float(v) for v in levels if str(v).strip() != ""]
    return GROUNDED if any(v >= 110.0 for v in values) else UNGROUNDED


def store_path() -> Path:
    """保存位置：%APPDATA%\\FatFishWorkbench\\grounding_design_ig.json（无 APPDATA 用用户目录）。"""
    base = os.environ.get("APPDATA") or str(Path.home())
    folder = Path(base) / "FatFishWorkbench"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / _FILE_NAME


def export_ig(ig_ka: float, **extra) -> Path:
    """把入地电流 I_G 保存下来，供接地设计模块导入。"""
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    data = {
        "ig_ka": float(ig_ka),
        "calc_time": now,      # 计算/导出时间（系统时间）
        "saved_at": now,
        "source": "入地电流计算",
    }
    data.update(extra)
    if "grounding_type" not in data:
        levels = str(data.get("voltage_set", "")).split("-")
        if any(str(v).strip() for v in levels):
            data["grounding_type"] = grounding_type_from_levels(levels)
    path = store_path()
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_ig() -> Optional[dict]:
    """接地设计模块导入用：读回最近一次保存的 I_G；没有或读坏了返回 None。"""
    path = store_path()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or "ig_ka" not in data:
        return None
    return data

