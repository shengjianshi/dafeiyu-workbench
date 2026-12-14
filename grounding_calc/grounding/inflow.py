"""经接地网入地故障电流——流经本站设备中性点的电流 I_n。

依据：GB/T 50065-2011 附录 B。附录 B 把 I_n 当作**已知输入**：

    I_g = (I_max − I_n)·S_f1     站内故障     (B.0.1-1)
    I_g = I_n·S_f2               站外故障     (B.0.1-2)

规范正文只要求「计算系统中各接地中性点间的故障电流分配」（4.2.1-1），
**没有给出分配公式**。本模块用零序网络分流模型补这一块，并在结果里
把模型前提写清楚，避免把工程近似伪装成规范条文。

模型（站内单相接地，忽略电阻、正负序相等）
-------------------------------------------

故障点看到的正序阻抗由三相短路电流定：

    Z1 = U_ph / I_k3

单相接地时 I_k1 = 3·U_ph / (2·Z1 + Z0)，于是零序阻抗比可以直接由
三相、单相两个短路电流反推：

    Z0 / Z1 = 3·I_k3 / I_k1 − 2

把零序网络看成两条并联支路：本站中性点支路 Z_T0（N 台同型主变并联），
与站外系统 Z_sys0。故障零序电流按阻抗反比分配：

    I_n / I_k1 = Z_sys0 / (Z_T0 + Z_sys0) = Z0 / Z_T0

    →   I_n = I_k1 · Z0 / Z_T0

由于并联等效恒小于任一分支，必然有 Z0 < Z_T0，这是一个很硬的自洽性
检查：若算出来 Z_T0 ≤ Z0，说明「短路电流 / 主变容量 / 中性点接地台数」
三者互不匹配，必须报错而不是硬算。

单台双绕组 YNd11 主变的零序阻抗取短路电抗：

    X_T = (Uk% / 100) · U_n² / S_N        [Ω]，U_n 单位 kV、S_N 单位 MVA

中性点经小电阻 R_n 接地时，零序网络里串 3·R_n。

⚠️ 边界（写进界面，别扩大解释）
- I_n 是对称有效值；计及直流分量的 I_G = D_f·I_g 由主模块算。
- 「有效接地」的量化门槛 X0/X1 ≤ 3 出自 IEEE Std 80 / DL/T 621 口径，
  GB/T 50065-2011 正文未给数值判据，本模块只作提示、不下结论。
- 三绕组、自耦变的零序阻抗与正序短路阻抗不成简单比例，需要手填
  ``zero_ohm``；不填时按 Uk% 近似并在说明里标注。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt
from typing import List, Optional, Sequence, Tuple

__all__ = [
    "Transformer",
    "InflowResult",
    "GroundCurrent",
    "ground_current",
    "compute",
    "explain",
    "WIRINGS",
    "LAYOUTS",
    "VOLTAGE_LEVELS",
    "S_BASE_MVA",
    "AVG_KV",
    "avg_voltage",
]

# ---------------------------------------------------------------------------
# 基准量（主人草稿口径：S_B = 100 MVA，U_B 取平均额定电压）
# ---------------------------------------------------------------------------

S_BASE_MVA = 100.0

#: 标称电压 → 平均额定电压（kV）
AVG_KV = {
    6.0: 6.3,
    10.0: 10.5,
    20.0: 21.0,
    35.0: 37.0,
    66.0: 69.0,
    110.0: 115.0,
    220.0: 230.0,
    330.0: 345.0,
    500.0: 525.0,
    750.0: 787.0,
}


#: 标称电压 → (最高电压, 平均电压, 标称电压)，GB/T 156
TAP_KV = {
    6.0: (7.2, 6.3, 6.0),
    10.0: (12.0, 10.5, 10.0),
    20.0: (24.0, 21.0, 20.0),
    35.0: (40.5, 37.0, 35.0),
    66.0: (72.5, 69.0, 66.0),
    110.0: (126.0, 115.0, 110.0),
    220.0: (252.0, 230.0, 220.0),
    330.0: (363.0, 345.0, 330.0),
    500.0: (550.0, 525.0, 500.0),
    750.0: (800.0, 787.0, 750.0),
}

#: 主分接电压覆盖：标称电压 → 基准电压（空则用平均电压）
_MAIN_TAPS = {}


def set_main_taps(taps) -> None:
    """设置主分接电压（标称电压 → 该档电压），影响 avg_voltage 的返回值。"""
    _MAIN_TAPS.clear()
    if taps:
        _MAIN_TAPS.update({float(k): float(v) for k, v in taps.items()})


def main_taps() -> dict:
    return dict(_MAIN_TAPS)


def avg_voltage(kv: float) -> float:
    """基准电压：默认平均额定电压；可被 set_main_taps 覆盖为主分接电压。"""
    v = float(kv)
    for k, tap in _MAIN_TAPS.items():
        if abs(k - v) < 1e-6:
            return tap
    for k, avg in AVG_KV.items():
        if abs(k - v) < 1e-6:
            return avg
    return v

# ---------------------------------------------------------------------------
# 选项表（界面直接用）
# ---------------------------------------------------------------------------

#: 标称电压等级（kV）
VOLTAGE_LEVELS: Tuple[float, ...] = (6.0, 10.0, 20.0, 35.0, 66.0, 110.0, 220.0, 330.0, 500.0, 750.0)

#: 变压器接线组别 → (零序是否成通路, 零序阻抗取法)
#: "uk"   = 取短路电抗 Uk%，双绕组 YNd 的常规做法
#: "none" = 无零序通路
#: "manual" = 必须手填（三绕组/自耦变与正序阻抗不成简单比例）
WIRINGS: Tuple[Tuple[str, str, bool, str], ...] = (
    ("YNd11", "双绕组 YNd11（高压侧中性点直接接地）", True, "uk"),
    ("YNd1", "双绕组 YNd1（高压侧中性点直接接地）", True, "uk"),
    ("Yd11", "双绕组 Yd11（无中性点，零序不通）", False, "none"),
    ("YNy0d11", "三绕组 YNy0d11（三圈变，标准组别 YNyn0d11）", True, "manual"),
    ("YNin0d11", "自耦 YNin0d11（自耦变，标准组别 YNa0d11）", True, "manual"),
    ("YNyn0d11", "三绕组 YNyn0d11（高、中压中性点接地）", True, "manual"),
    ("YNa0d11", "自耦 YNa0d11（中性点直接接地）", True, "manual"),
)

#: 系统接线（只影响示意与说明，不改变数值模型）
LAYOUTS: Tuple[Tuple[str, str], ...] = (
    ("double_source", "双电源（对端有零序源）"),
    ("ring", "环网"),
    ("terminal", "终端站（本站为主）"),
    ("sectional", "单母线分段（分列运行）"),
    ("bridge", "桥形接线"),
    ("unit", "变压器—线路组"),
)

_WIRING_MAP = {key: (label, grounded, how) for key, label, grounded, how in WIRINGS}
_LAYOUT_MAP = dict(LAYOUTS)

_TOL = 1e-9


def _positive(name: str, value: float) -> float:
    v = float(value)
    if not v > 0.0:
        raise ValueError("%s 必须大于 0，收到 %s" % (name, v))
    return v


# ---------------------------------------------------------------------------
# 输入：一台（组）变压器
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Transformer:
    """站内一台（或一组同型）主变，参数按故障侧折算。

    count       同型台数
    capacity_mva 单台额定容量（MVA）
    uk_percent   高压—低压（或高压—中压）短路阻抗 Uk%
    wiring       接线组别，见 WIRINGS
    neutral_resistor_ohm  中性点接地电阻（Ω），直接接地填 0
    zero_ohm     单台零序阻抗（Ω，折算到故障侧）。给了就覆盖 Uk% 估算，
                 三绕组/自耦变建议填厂家零序参数
    grounded     是否提供零序通路；None 时按接线组别判断
    """

    capacity_mva: float
    uk_percent: float = 0.0
    count: int = 1
    wiring: str = "YNd11"
    neutral_resistor_ohm: float = 0.0
    zero_ohm: Optional[float] = None
    grounded: Optional[bool] = None

    def __post_init__(self) -> None:
        if self.wiring not in _WIRING_MAP:
            raise ValueError("未知的变压器接线组别 %r" % (self.wiring,))
        if int(self.count) < 1:
            raise ValueError("变压器台数必须 ≥ 1，收到 %s" % (self.count,))
        _positive("变压器容量", self.capacity_mva)
        if self.zero_ohm is None:
            if self.grounded is False or not _WIRING_MAP[self.wiring][1]:
                pass
            elif self.uk_percent <= 0.0:
                raise ValueError(
                    "变压器 Uk%% 必须大于 0（或直接填零序阻抗 zero_ohm）"
                )
        if self.neutral_resistor_ohm < 0.0:
            raise ValueError("中性点接地电阻不能为负")

    @property
    def provides_zero_sequence(self) -> bool:
        if self.grounded is not None:
            return bool(self.grounded)
        return _WIRING_MAP[self.wiring][1]

    @property
    def wiring_label(self) -> str:
        return _WIRING_MAP[self.wiring][0]

    @property
    def how(self) -> str:
        return _WIRING_MAP[self.wiring][2]

    def unit_reactance_ohm(self, voltage_kv: float) -> Optional[float]:
        """单台支路零序阻抗（Ω）：X_T（或手填值）+ 3·R_n。"""
        if not self.provides_zero_sequence:
            return None
        if self.zero_ohm is not None:
            x = _positive("零序阻抗", self.zero_ohm)
        else:
            x = (self.uk_percent / 100.0) * voltage_kv * voltage_kv / self.capacity_mva
        return x + 3.0 * self.neutral_resistor_ohm


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class InflowResult:
    """一次站内单相接地故障计算的全部中间量与结论。单位：kV / kA / Ω。"""

    voltage_kv: float
    ik3_ka: float
    ik1_ka: float
    u_ph_kv: float
    z1_ohm: float
    z0_ohm: float
    z0_z1: float
    zt0_ohm: Optional[float]
    zs0_ohm: Optional[float]
    i0_ka: float
    in_ka: float
    residual_ka: float
    unit_ohm: Tuple[Optional[float], ...] = ()
    layout: str = "double_source"
    effective_grounding: bool = True
    s_base_mva: float = S_BASE_MVA
    u_base_kv: float = 0.0
    i_base_ka: float = 0.0
    z_base_ohm: float = 0.0
    notes: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()

    @property
    def ratio(self) -> float:
        """I_n / I_k1，本站中性点承担的份额。"""
        return self.in_ka / self.ik1_ka

    @property
    def layout_label(self) -> str:
        return _LAYOUT_MAP.get(self.layout, self.layout)

    # ---- 标幺值（主人草稿口径：S_B=100MVA、U_B=平均额定电压）------------
    # 注意：标幺值按草稿定义直接由短路电流反推（X_I*=1/I_k3*），
    # 与“Ω 值 ÷ Z_B”相差 U_B/U_n 的一档（平均额定电压惯例，约 4%）。
    @property
    def x1_pu(self) -> Optional[float]:
        """系统侧正序电抗标幺值 X_I* = 1/I_k3*（= X_s1*）。"""
        if not self.i_base_ka:
            return None
        return self.i_base_ka / self.ik3_ka

    @property
    def x0_pu(self) -> Optional[float]:
        """零序并联总电抗标幺值 X⁰* = 3/I_k1* − 2X_I*。"""
        if not self.i_base_ka:
            return None
        return 3.0 * self.i_base_ka / self.ik1_ka - 2.0 * self.x1_pu

    @property
    def xt0_pu(self) -> Optional[float]:
        """主变零序电抗标幺值 X_T* = (U_k%/100)·(S_B/S_N)·(U_N/U_B)²（含并联台数）。

        zt0_ohm 是 U_N 基准的物理值，除以 Z_B = U_B²/S_B 就自动带上了 (U_N/U_B)²。
        """
        if self.zt0_ohm is None or not self.z_base_ohm:
            return None
        return self.zt0_ohm / self.z_base_ohm

    @property
    def xs0_pu(self) -> Optional[float]:
        """系统侧零序电抗标幺值（由单台 Z_T 反推、不随台数变）。"""
        if not self.z_base_ohm or self.zs0_ohm is None:
            return None
        return self.zs0_ohm / self.z_base_ohm

    @property
    def ik3_pu(self) -> Optional[float]:
        return None if not self.i_base_ka else self.ik3_ka / self.i_base_ka

    @property
    def ik1_pu(self) -> Optional[float]:
        return None if not self.i_base_ka else self.ik1_ka / self.i_base_ka

    @property
    def in_pu_ka(self) -> Optional[float]:
        """草稿的显式分流式：I_n = I_k1·X_s0*/(X_s0*+X_T*)。

        与 ``in_ka``（有名值）在电流基准一致时相同；按平均额定电压折算标幺时
        会差 U_B/U_n 一档（同 U_B 口径下的系统误差）。
        """
        x0 = self.xs0_pu
        xt = self.xt0_pu
        if x0 is None or xt is None or (x0 + xt) <= 0.0:
            return None
        return self.ik1_ka * x0 / (x0 + xt)


@dataclass(frozen=True)
class GroundCurrent:
    """附录 B 整流链：I_n → I_g → I_G → 允许接地电阻。"""

    sf1: float                 # 站内分流系数
    sf2: float                 # 站外分流系数
    df: float                  # 衰减系数（暂取 1）
    ig_station: float          # 站内：(I_max − I_n)·S_f1（kA）
    ig_outside: float          # 站外：I_n·S_f2（kA）
    ig_ka: float               # 取两者较大（kA）
    ig_ground_ka: float        # I_G = D_f·I_g（kA）
    r_allow_ohm: Optional[float]   # 2000 / I_G（Ω）
    mode: str                  # "站内" / "站外"


def ground_current(res: "InflowResult", sf1: float = 0.5, sf2: float = 0.9,
                   df: float = 1.0) -> GroundCurrent:
    """由 I_n 继续算到 I_G：4.2.1-1 判据用 I_G。

    I_max 取本站单相接地电流 I_k1；站内、站外两种故障取较大者。
    """
    for name, value in (("站内分流系数", sf1), ("站外分流系数", sf2)):
        if not 0.0 <= value <= 1.0:
            raise ValueError("%s 应在 0~1 之间，收到 %g" % (name, value))
    if df <= 0.0:
        raise ValueError("衰减系数 D_f 应大于 0，收到 %g" % df)

    imax = res.ik1_ka
    ig_station = max(0.0, imax - res.in_ka) * sf1
    ig_outside = res.in_ka * sf2
    if ig_station >= ig_outside:
        ig, mode = ig_station, "站内"
    else:
        ig, mode = ig_outside, "站外"
    ig_ground = df * ig
    r_allow = (2000.0 / ig_ground) if ig_ground > 0 else None
    return GroundCurrent(
        sf1=sf1, sf2=sf2, df=df,
        ig_station=ig_station, ig_outside=ig_outside,
        ig_ka=ig, ig_ground_ka=ig_ground,
        r_allow_ohm=r_allow, mode=mode,
    )


# ---------------------------------------------------------------------------
# 计算
# ---------------------------------------------------------------------------


def _parallel(values: Sequence[float]) -> Optional[float]:
    """支路并联。空列表（无零序通路）返回 None（相当于无穷大）。"""
    vals = [v for v in values if v is not None and v > 0.0]
    if not vals:
        return None
    return 1.0 / sum(1.0 / v for v in vals)


def compute(
    voltage_kv: float,
    ik3_ka: float,
    ik1_ka: float,
    transformers: Sequence[Transformer],
    layout: str = "double_source",
) -> InflowResult:
    """站内单相接地时，流经本站中性点的故障电流 I_n。

    参数
    ----
    voltage_kv : 故障点标称电压（线电压，kV）
    ik3_ka     : 该点三相短路电流（kA，对称有效值）
    ik1_ka     : 该点单相接地短路电流（kA，对称有效值）
    transformers : 站内提供/不提供零序通路的主变列表
    layout     : 系统接线，仅用于提示文字

    抛出
    ----
    ValueError : 输入不自洽（如零序阻抗比 ≤ 0，或 Z_T0 ≤ Z0）
    """
    u = _positive("电压等级", voltage_kv)
    ik3 = _positive("三相短路电流 I_k3", ik3_ka)
    ik1 = _positive("单相短路电流 I_k1", ik1_ka)

    u_ph = u / sqrt(3.0)

    # 基准（教材口径：S_B=100MVA，U_B=平均额定电压）
    u_base = avg_voltage(u)
    i_base = S_BASE_MVA / (sqrt(3.0) * u_base)
    z_base = u_base * u_base / S_BASE_MVA

    # ① 由三相短路得系统正序电抗：I_k3/I_B = 1/X_I  →  X_I = I_B/I_k3
    x1_pu = i_base / ik3

    # ② 由单相接地式直接解零序并联总：I_B/I_k1 = (2X_I + X0∥XT)/3
    #    →  X0∥XT = 3·I_B/I_k1 − 2·X_I
    x0_par = 3.0 * i_base / ik1 - 2.0 * x1_pu
    if x0_par <= _TOL:
        raise ValueError(
            "零序并联总电抗 X0∥XT = 3·I_B/I_k1 − 2·X_I = %.6f ≤ 0，数据不合理：\n"
            "单相接地电流不可能大于三相短路电流的 1.5 倍，请核对三相 / 单相两个电流。"
            % x0_par
        )

    # ③ 台数先折算：X_T1 → X_T = X_T1/N（台数只影响 X_T）
    xt1_list: List[Optional[float]] = []
    xt_list: List[Optional[float]] = []
    for t in transformers:
        x_ohm = t.unit_reactance_ohm(u)      # 单台（Ω，含 3R_n）
        if x_ohm is None:
            xt1_list.append(None)
            xt_list.append(None)
        else:
            x_pu = x_ohm / z_base
            xt1_list.append(x_pu)
            xt_list.append(x_pu / float(t.count))
    xt1 = _parallel(xt1_list)                # 单台
    xt = _parallel(xt_list)                  # X_T = X_T1/N

    if xt is not None and xt <= x0_par * (1.0 + 1e-12):
        raise ValueError(
            "主变零序电抗 X_T = %.6f ≤ 零序并联总 X0∥XT = %.6f，两者矛盾：\n"
            "（并联等效必然小于任一分支）请核对——\n"
            "  1) 单相短路电流是否偏小，或三相短路电流是否偏大；\n"
            "  2) 主变容量 / Uk%% 是否填错（容量偏大会把 X_T 压小）；\n"
            "  3) 是否漏了其他中性点接地设备（站用变、接地变、发电机等）。"
            % (xt, x0_par)
        )

    # ④ 解系统零序：X0∥XT = X_0·X_T/(X_0+X_T)  →  X_0 = X_T·(X0∥XT)/(X_T − X0∥XT)
    xs0 = None
    if xt is not None and (xt - x0_par) > x0_par * 1e-9:
        xs0 = xt * x0_par / (xt - x0_par)

    # ⑤ 入地电流：I_n = I_k1·X_0/(X_0 + X_T)
    in_ka = 0.0 if (xs0 is None or xt is None) else ik1 * xs0 / (xs0 + xt)
    residual = ik1 - in_ka

    z1 = x1_pu * z_base
    z0 = x0_par * z_base
    zt0 = None if xt is None else xt * z_base
    zs0 = None if xs0 is None else xs0 * z_base
    ratio = (z0 / z1) if z1 else 0.0

    notes: List[str] = [
        "依据 GB/T 50065-2011 附录 B：(B.0.1-1) I_g = (I_max − I_n)·S_f1，"
        "本站内故障取 I_max = I_k1",
        "零序分流模型：I_n = I_k1·X_s0/(X_s0 + X_T·)，X_s0 由单台主变阻抗反推后固定，"
        "多台只让 X_T 并联减小、分流增多（不超 I_k1）；Z0/Z1 由三相、单相短路电流反推，"
        "模型前提为正、负序阻抗相等且忽略电阻",
        "「有效接地」的量化门槛 X0/X1 ≤ 3 属 IEEE Std 80 / DL/T 621 口径，"
        "GB/T 50065-2011 正文未给数值判据，此处仅作提示",
    ]
    warnings: List[str] = []

    if zt0 is None:
        warnings.append(
            "站内没有提供零序通路的中性点（主变 Yd / 中性点不接地），I_n = 0，"
            "故障电流全部经接地网入地；应改按 4.2.1-2（不接地、谐振或高电阻接地）"
            "的 120/I_g 且 ≤4Ω 校核。"
        )
    if ratio > 3.0:
        warnings.append(
            "Z0/Z1 = %.2f > 3：该点零序阻抗偏大，按上述口径已不属于有效接地系统，"
            "请核对是否应走 4.2.1-2 路径。" % ratio
        )
    if in_ka > 0.9 * ik1:
        warnings.append(
            "I_n/I_k1 = %.1f%%：本站中性点几乎承担了全部故障电流，"
            "入地电流很小，注意这是否与实际接线相符。" % (100.0 * in_ka / ik1)
        )
    if residual > 0.9 * ik1:
        warnings.append(
            "I_n/I_k1 只有 %.1f%%：本站主变中性点分流能力弱，"
            "绝大部分故障电流要经接地网入地，I_G 会很大，接地电阻要求会非常苛刻。"
            % (100.0 * in_ka / ik1)
        )
    if layout == "terminal" and in_ka < 0.95 * ik1:
        warnings.append(
            "选的是终端站，但算得本站中性点只承担 %.1f%% 的故障电流；"
            "终端站通常 I_n ≈ I_k1，请核对短路电流与主变容量是否配套。"
            % (100.0 * in_ka / ik1)
        )

    # 教材口径：U_B 取平均额定电压；X_T* 换算时多一步 (U_N/U_B)²（见 xt0_pu）
    u_base = avg_voltage(u)
    i_base = S_BASE_MVA / (sqrt(3.0) * u_base)
    z_base = u_base * u_base / S_BASE_MVA

    notes.append(
        "标幺基准：S_B = %g MVA，U_B = %g kV（故障侧标称电压），I_B = %.4f kA，Z_B = %.3f Ω；"
        "X_s1* = 1/I_k3*，X_T* = (U_k%%/100)·(S_B/S_N)，X_s0* = X⁰*·X_T*/(X_T* − X⁰*)"
        % (S_BASE_MVA, u_base, i_base, z_base)
    )

    return InflowResult(
        voltage_kv=u,
        ik3_ka=ik3,
        ik1_ka=ik1,
        u_ph_kv=u_ph,
        z1_ohm=z1,
        z0_ohm=z0,
        z0_z1=ratio,
        zt0_ohm=zt0,
        zs0_ohm=zs0,
        i0_ka=ik1 / 3.0,
        in_ka=in_ka,
        residual_ka=residual,
        unit_ohm=tuple(xt_list),
        layout=layout,
        effective_grounding=ratio <= 3.0,
        u_base_kv=u_base,
        i_base_ka=i_base,
        z_base_ohm=z_base,
        notes=tuple(notes),
        warnings=tuple(warnings),
    )


def explain(res: InflowResult) -> str:
    """给界面/计算书用的多行说明。"""
    lines = [
        "%g kV 母线，三相短路 I_k3 = %g kA，单相接地 I_k1 = %g kA（%s）"
        % (res.voltage_kv, res.ik3_ka, res.ik1_ka, res.layout_label),
        "",
        "① 正序阻抗   Z1 = U_ph/I_k3 = %.4g/%.4g = %.4f Ω"
        % (res.u_ph_kv, res.ik3_ka, res.z1_ohm),
        "② 零序阻抗比 Z0/Z1 = 3·I_k3/I_k1 − 2 = %.4f" % res.z0_z1,
        "③ 零序阻抗   Z0 = %.4f Ω" % res.z0_ohm,
        "④ 零序电流   I_0 = I_k1/3 = %.4f kA" % res.i0_ka,
    ]
    if res.zt0_ohm is None:
        lines.append("⑤ 中性点支路 Z_T0 = ∞（无零序通路）")
        lines.append("⑥ I_n = 0 kA —— 全部 %.4f kA 经接地网入地" % res.residual_ka)
    else:
        lines.append("⑤ 中性点支路 Z_T = %.4f Ω（多台并联后）" % res.zt0_ohm)
        lines.append(
            "⑥ 系统零序 Z_s0 = %.4f Ω（由单台 Z_T 反推，不随台数变）" % (res.zs0_ohm or 0.0)
        )
        lines.append(
            "⑦ I_n = I_k1·Z_s0/(Z_s0 + Z_T) = %.4f kA（占 I_k1 的 %.1f%%）"
            % (res.in_ka, 100.0 * res.ratio)
        )
        lines.append(
            "⑧ 入地对称电流原料 I_max − I_n = %.4f kA"
            "（再乘分流系数 S_f1 与衰减系数 D_f 得 I_G）" % res.residual_ka
        )
    for w in res.warnings:
        lines.append("! " + w)
    return "\n".join(lines)









