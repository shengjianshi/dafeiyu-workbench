# -*- coding: utf-8 -*-
"""接触电位差 / 跨步电位差（GB/T 50065-2011 4.2.2 + 附录 D）。

两条链：
1) 允许值（4.2.2）
   - 有效接地 / 低电阻接地（4.2.2-1/-2）：
       U_t = (174 + 0.17·ρ_s·C_s)/√t_s
       U_s = (174 + 0.70·ρ_s·C_s)/√t_s
   - 6~66kV 不接地 / 谐振 / 高电阻（不迅速切除，4.2.2-3/-4）：
       U_t = 50 + 0.05·ρ_s·C_s
       U_s = 50 + 0.20·ρ_s·C_s
2) 实际值（附录 D，均匀土壤、等间距布置）

主人 2026-12-16 定的口径：
- t_s 就同热稳定那个 t_e 输入
- D 取两个方向间距的平均（等间距近似）
- n 用 D.0.3-5~9 的 n_a·n_b·n_c·n_d 公式（不用 √(n1·n2) 简化）
- L_R 是所有垂直接地极的总长（376 根 × 3 m = 1128 m）
- 公式里的 ρ 用设计值 ρ × 季节系数
- ρ_s（人站的地方）先固定 200 Ω·m、C_s=1；
  以后上三种表层方法（铺碎石 / 铺沥青 / 铺绝缘水泥）再换各自的参数
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .design import GridLayout

#: 人站的地表层电阻率先按固定 200 Ω·m（主人 2026-12-16）
DEFAULT_SURFACE_RHO = 200.0
#: 先 C_s = 1（还没上三种表层方法）
DEFAULT_CS = 1.0

#: 表层处理的三个方法（主人 2026-12-16）：铺碎石 / 铺沥青 / 铺绝缘水泥
SURFACE_METHODS = ("铺碎石", "铺沥青", "铺绝缘水泥")

#: 三种高阻表层都按 5000 Ω·m 走（主人 2026-12-17）→ 不做三选一，统一叫「加绝缘措施」
SURFACE_RHO_INSULATED = 5000.0

#: 算不够时的提示文案（页面用）
INSULATION_HINT = "接触/跨步电位差不满足，建议加绝缘表层（ρ_s=5000 Ω·m）复核"

#: 高阻表层的厚度默认 100 mm（主人：土建标准图集上大概是 100mm；具体看土建专业）
SURFACE_THICKNESS = 0.1
#: 人脚金属圆盘的半径 b（附录 C 规定取 0.08 m）
FOOT_DISC_RADIUS = 0.08


def surface_attenuation(
    rho: float,
    rho_s: float,
    h_s: float,
    b: float = FOOT_DISC_RADIUS,
) -> float:
    """附录 C 的表层衰减系数 C_s（镜像法级数，两个同轴圆盘相距 2n·h_s）。

        C_s = 1 + Σ_{n≥1} Kⁿ · (16b/ρ_s) · R_m(2nh_s)
            = 1 + Σ_{n≥1} Kⁿ · (4/π) · asin( b / √(b² + (2n·h_s)²) )
        K = (ρ − ρ_s)/(ρ + ρ_s)            （C.0.1-4）
        R_m(2nh_s) = ρ_s/(4πb)·asin(...)   （C.0.1-6，取 r=0 同轴）

    b = 0.08 m（人脚金属圆盘半径，附录 C 的规定）。
    级数在 |K| 接近 1 时收敛慢（交替级数），这里一直加到项 < 1e-14 或 200000 项。
    """
    if rho <= 0 or rho_s <= 0 or h_s <= 0 or b <= 0:
        raise ValueError("C_s 的参数必须大于 0")
    k = (rho - rho_s) / (rho + rho_s)
    if k == 0.0:
        return 1.0
    s = 0.0
    for n in range(1, 200001):
        term = (k ** n) * (4.0 / math.pi) * math.asin(b / math.hypot(b, 2.0 * n * h_s))
        s += term
        if abs(term) < 1e-14:
            break
    return 1.0 + s


@dataclass(frozen=True)
class TouchStepAllowable:
    """4.2.2 的允许值（V）以及用的是哪一款。"""

    U_t: float
    U_s: float
    formula: str


def allowable_touch_step(
    grounding_type: str = "有效接地",
    rho_s: float = DEFAULT_SURFACE_RHO,
    cs: float = DEFAULT_CS,
    t_s: float = 1.0,
) -> TouchStepAllowable:
    """4.2.2 允许接触/跨步电位差。

    有效接地 → (174 + 0.17 ρ_s C_s)/√t_s、 (174 + 0.7 ρ_s C_s)/√t_s
    非有效（6~66kV 不接地/谐振/高电阻，不迅速切除）→ 50 + 0.05 ρ_s C_s、50 + 0.2 ρ_s C_s
    """
    if rho_s < 0 or cs < 0:
        raise ValueError("ρ_s / C_s 不能为负")
    if t_s <= 0:
        raise ValueError("t_s 必须大于 0")

    if grounding_type == "有效接地":
        return TouchStepAllowable(
            U_t=(174.0 + 0.17 * rho_s * cs) / math.sqrt(t_s),
            U_s=(174.0 + 0.70 * rho_s * cs) / math.sqrt(t_s),
            formula="4.2.2-1/-2",
        )
    return TouchStepAllowable(
        U_t=50.0 + 0.05 * rho_s * cs,
        U_s=50.0 + 0.20 * rho_s * cs,
        formula="4.2.2-3/-4",
    )


@dataclass(frozen=True)
class TouchStepResult:
    """附录 D 的中间量 + 接触/跨步电位差，以及和 4.2.2 允许值的比较。"""

    n: float            # 一个方向的平行导体数（n_a·n_b·n_c·n_d）
    D_m: float          # 平行导体间距（两方向平均）
    K_h: float
    K_ii: float
    K_m: float          # 网孔电压几何校正系数
    K_s: float          # 跨步电位差几何校正系数
    K_i: float          # 接地网不规则校正系数
    L_M: float          # 有效埋设长度（m）
    L_s: float          # 跨步计算的等效长度（m）
    rho_design: float   # ρ × 季节系数
    U_m: float          # 网孔电压（接触电位差最大值）
    U_s: float          # 最大跨步电位差
    U_t_allow: float
    U_s_allow: float
    cs: float = DEFAULT_CS                 # 用的表层衰减系数
    rho_s: float = DEFAULT_SURFACE_RHO     # 用的表层电阻率
    h_s: Optional[float] = None            # 表层厚度（没给就是 None）

    @property
    def touch_passed(self) -> bool:
        return self.U_m <= self.U_t_allow

    @property
    def step_passed(self) -> bool:
        return self.U_s <= self.U_s_allow

    @property
    def passed(self) -> bool:
        return self.touch_passed and self.step_passed

    @property
    def touch_ratio(self) -> float:
        return self.U_m / self.U_t_allow

    @property
    def step_ratio(self) -> float:
        return self.U_s / self.U_s_allow


def touch_step_calc(
    layout: GridLayout,
    ig_ka: float,
    rho: float,
    season: float = 1.0,
    h_m: float = 0.8,
    d_m: float = 0.03,
    L_R: float = 0.0,
    rod_length_m: float = 3.0,
    t_s: float = 1.0,
    rho_s: float = DEFAULT_SURFACE_RHO,
    cs: Optional[float] = None,
    grounding_type: str = "有效接地",
    k_ii: float = 1.0,
    h_s: Optional[float] = None,
    L_R_deep: float = 0.0,
    deep_length_m: Optional[float] = None,
) -> TouchStepResult:
    """GB/T 50065-2011 附录 D：均匀土壤里等间距布置接地网的接触/跨步电位差。

    参数
    ----
    layout : design.grid_layout(...) 的结果（提供 A、L₀、L_c、L_x、L_y、sx、sy）
    ig_ka  : 入地电流 I_G (kA)
    rho    : 实测土壤电阻率 (Ω·m)；内部乘 season 成 ρ设计
    h_m    : 接地网埋深 (m)
    d_m    : 接地导体等效直径 (m) —— 扁钢 d = b/2
    L_R    : 所有垂直接地极的总长度 (m)（376 根 × 3 m = 1128）
    rod_length_m : 单根垂直接地极长度 L_r (m)
    rho_s  : 人站的地表层电阻率；默认 200（不加措施）
    cs     : 表层衰减系数；**不传**时：给了 h_s → 按附录 C 的 surface_attenuation 算；
             没给 h_s → C_s=1
    h_s    : 表层厚度 (m)；土建标准图集大概 100mm → SURFACE_THICKNESS=0.1
    k_ii   : 1.0（沿周边/四角有垂直接地极时按规范取 1；我们的极是满布的）
    L_R_deep : 深井接地极总长（井数 × 井深，m）——主人 2026-12-17：**深井也当垂直接地极**
               L_M、L_s 里都要算上（按自己的单根长度单独套系数）
    deep_length_m : 单口深井长度 (m)；不给就用 rod_length_m
    """
    if ig_ka <= 0 or rho <= 0 or season <= 0 or h_m <= 0 or d_m <= 0 or t_s <= 0:
        raise ValueError("接触/跨步计算参数必须大于 0")
    if L_R < 0 or rod_length_m <= 0 or L_R_deep < 0:
        raise ValueError("L_R 不能为负，垂直接地极长度必须大于 0")

    rho_d = rho * season
    Lx, Ly = layout.length_m, layout.width_m
    S = layout.area_m2
    Lp = layout.perimeter_m
    Lc = layout.total_length_m
    D = (layout.sx_m + layout.sy_m) / 2.0
    Dm = math.hypot(Lx, Ly)

    # D.0.3-5 ~ 9：n = n_a·n_b·n_c·n_d
    n_a = 2.0 * Lc / Lp
    n_b = math.sqrt(Lp / (4.0 * math.sqrt(S)))
    n_c = (Lx * Ly / S) ** (0.7 * S / (Lx * Ly))
    n_d = Dm / math.sqrt(Lx * Lx + Ly * Ly)
    n = n_a * n_b * n_c * n_d

    # D.0.3-2 / -3
    K_h = math.sqrt(1.0 + h_m)
    K_m = (1.0 / (2.0 * math.pi)) * (
        math.log(D * D / (16.0 * h_m * d_m)
                 + (D + 2.0 * h_m) ** 2 / (8.0 * D * d_m)
                 - h_m / (4.0 * d_m))
        + (k_ii / K_h) * math.log(8.0 / (math.pi * (2.0 * n - 1.0)))
    )
    K_i = 0.644 + 0.148 * n

    # D.0.3-11/12 有效埋设长度
    #   深井也是垂直接地极：L_R_deep（井数×井深）要计入 L_M，并按自己的单根长度套系数
    diag = math.hypot(Lx, Ly)
    L_M = Lc
    if L_R > 0:
        L_M += (1.55 + 1.22 * rod_length_m / diag) * L_R
    L_R_well = float(L_R_deep or 0.0)
    if L_R_well > 0:
        lr_well = deep_length_m if deep_length_m else rod_length_m
        L_M += (1.55 + 1.22 * lr_well / diag) * L_R_well

    U_m = rho_d * ig_ka * 1000.0 * K_m * K_i / L_M

    # D.0.3-13/-14/-15
    K_s = (1.0 / math.pi) * (
        1.0 / (2.0 * h_m) + 1.0 / (D + h_m) + (1.0 - 0.5 ** (n - 2.0)) / D
    )
    L_s = 0.75 * Lc + 0.85 * (L_R + L_R_well)
    U_s = rho_d * ig_ka * 1000.0 * K_s * K_i / L_s

    if cs is None:
        if h_s is not None and h_s > 0:
            cs_eff = surface_attenuation(rho_d, rho_s, h_s)
        else:
            cs_eff = DEFAULT_CS
    else:
        if cs < 0:
            raise ValueError("C_s 不能为负")
        cs_eff = cs

    allow = allowable_touch_step(grounding_type, rho_s, cs_eff, t_s)
    return TouchStepResult(
        n=n, D_m=D, K_h=K_h, K_ii=k_ii, K_m=K_m, K_s=K_s, K_i=K_i,
        L_M=L_M, L_s=L_s, rho_design=rho_d, U_m=U_m, U_s=U_s,
        U_t_allow=allow.U_t, U_s_allow=allow.U_s,
        cs=cs_eff, rho_s=rho_s, h_s=h_s,
    )


def local_dense_touch_estimate(
    result: TouchStepResult,
    d_m: float,
    D_loc: float = 1.0,
    h_loc: float = 0.8,
    k_ii: float = 1.0,
):
    """局部加密（粗估）：只把 K_m 里的 D、h 换成局部网孔间距 D_loc、局部埋深 h_loc。

    K_i、L_M 仍用整个地网 result 里的值（上层加密网与下层网四周/底部连通，同一电位）。
    只是量级估算，**不是规范算法**。
    返回 (K_m_loc, U_m_loc)。
    """
    if d_m <= 0 or D_loc <= 0 or h_loc <= 0:
        raise ValueError("局部加密粗估：d、D、h 必须大于 0")
    K_h_loc = math.sqrt(1.0 + h_loc)
    km = (1.0 / (2.0 * math.pi)) * (
        math.log(D_loc * D_loc / (16.0 * h_loc * d_m)
                 + (D_loc + 2.0 * h_loc) ** 2 / (8.0 * D_loc * d_m)
                 - h_loc / (4.0 * d_m))
        + (k_ii / K_h_loc) * math.log(8.0 / (math.pi * (2.0 * result.n - 1.0))))
    return km, result.U_m * km / result.K_m