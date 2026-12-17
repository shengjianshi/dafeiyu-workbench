# -*- coding: utf-8 -*-
"""接地设计内核（GB/T 50065-2011）：允许接地电阻 → 导体选型 → A.0.3 水平地网电阻。

三块，按主人 2026-12-16 定的口径：

1. 允许接地电阻（4.2.1）
   - 有效接地 / 低电阻接地：R ≤ 2000 / I_G      （I_G 单位 A）
   - 不接地 / 谐振 / 高电阻：先按 4 Ω（过渡口径，主人定的，先不折腾 120/I_g）

2. 导体选型（附录 E.0.1 + 条文说明 4.3.6 表 1）
   - 接地引下线：S_引 = ⌈(I_G / C)·√t_e⌉        全量
   - 水平接地网：S_网 = ⌈0.75·S_引⌉              取引下线面积的 75%
   - 腐蚀：热镀锌扁钢 0.065 mm/a（总厚度），ΔT = 0.065 × 设计年限（默认 40 年）
   - 常用扁钢里挑第一个满足 b·(t − ΔT) ≥ S_网 的（按截面积从小到大）

3. 水平地网（附录 A.0.3，边缘闭合）
   - R_n = α₁·R_e
   - α₁ = (3·ln(L₀/√S) − 0.2)·√S/L₀
   - R_e = 0.213·ρ/√S·(1+B) + ρ/(2πL)·(ln(S/(9hd)) − 5B)
   - B = 1/(1 + 4.6·h/√S)
   - ρ 用设计值：ρ_设计 = ρ × 季节系数（公式对 ρ 是线性的，等价于 R × K季）
   - 扁钢等效直径 d = b / 2（附录 A 表 A.0.1-3）

布置规则（主人定的）：均压带间距 6~10 m，先按 6 m 分跨 → n = floor(边长/6)，
间距 s = 边长/n（把剩下的零头摊开，四周正好填满）；若 s 超过 10 m
（只有边长 10~12 m 这种短边会出现），就分成 2 跨、两格都摊开。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

#: 钢的热稳定系数（初始 40℃、允许 400℃）——GB/T 50065-2011 附录 E.0.2
C_STEEL = 70.0

#: 水平接地网取接地引下线截面的比例（设计口径）
GRID_SECTION_RATIO = 0.75

#: 热镀锌扁钢年平均最大腐蚀速率（总厚度，mm/a）——GB/T 50065-2011 条文说明 4.3.6 表 1
CORROSION_RATE = 0.065

#: 设计使用年限默认值（年）——主人定的默认 40
DEFAULT_YEARS = 40.0

#: 常用热镀锌扁钢 (宽 b, 厚 t) mm，按截面积从小到大（主人 2026-12-16 给的表）
FLAT_BARS: Tuple[Tuple[float, float], ...] = (
    (50.0, 4.0), (50.0, 6.0), (60.0, 6.0), (60.0, 8.0),
    (80.0, 8.0), (80.0, 10.0), (100.0, 10.0), (125.0, 10.0),
)

#: 均压带间距范围（m）
SPACING_MIN = 6.0
SPACING_MAX = 10.0

#: 埋深默认值（m）——4.3.2 说埋深不宜小于 0.8 m
DEFAULT_DEPTH = 0.8

#: 接地方式的取值（来自 grounding_link / 入地电流页的 grounding_type）
TYPE_EFFECTIVE = "有效接地"
TYPE_INEFFECTIVE = "非有效接地"

#: 非有效接地（不接地 / 谐振 / 高电阻）过渡口径的允许值上限（Ω）
INEFFECTIVE_LIMIT = 4.0

#: 垂直接地极 = 热镀锌钢棒（主人 2026-12-16 给）：直径 17.3 mm、每根长 3 m
ROD_DIAMETER_MM = 17.3
ROD_LENGTH_M = 3.0

#: 垂直接地极填充率：全站交点里按 85% 放
DEFAULT_FILL = 0.85

#: 利用系数 η —— 表 F.0.4「以水平接地极连接的垂直接地极」的冲击利用系数 η_i。
#: 表中：2 根 → 0.80~0.85；3 根 → 0.70~0.80；4 根 → 0.70~0.75；6 根 → 0.65~0.70。
#: 备注：较小值用于 D/l = 2 时 —— 我们的 D=6m、l=3m 正好 D/l=2，取每档较小值。
#: 超过 6 根 → 取 0.65（主人 2026-12-16 明确：表里 6 根就是 0.65，再多也按 0.65）。
ETA_BY_COUNT = ((2, 0.80), (3, 0.70), (4, 0.70), (6, 0.65))
UTILIZATION_ETA = 0.65


def utilization_eta(count: int) -> float:
    """表 F.0.4 的 η_i（以水平接地极连接的垂直接地极，取每档较小值）。

    n=2 → 0.80，n=3 → 0.70，n=4 → 0.70，n=6 → 0.65；超过 6 根 → 0.65。
    **n=1：单根没有相互屏蔽 → 取 1.0**（表里从 2 根起，1 根本身没有这一档）。
    """
    if count <= 0:
        raise ValueError("根数必须大于 0")
    if count == 1:
        return 1.0
    for k, v in ETA_BY_COUNT:
        if count <= k:
            return v
    return UTILIZATION_ETA


# --------------------------------------------------------------------------- #
# 1) 允许接地电阻
# --------------------------------------------------------------------------- #
#: 4.2.1-1：有效接地 R ≤ 2000/I_G；
#: 4.2.1-1 第 2 款：不符合时可经技术经济比较增大 R，**符合 4.3.3 条时地电位升高可提高至 5 kV**
GPR_LIMIT_DEFAULT_V = 2000.0
GPR_LIMIT_RAISED_V = 5000.0

#: 4.3.3-4-1)：站用变 0.4 kV 绕组短时(1min)交流耐受电压应比地电位升高 40%
#:   → 耐受电压 ≥ 1.4 × 地电位升高
LV_BACKFLASH_MARGIN = 1.4
#: 0.4 kV 绕组 1 min 工频耐受电压默认 3000 V（GB 1094.11 干式变的典型值；可改）
LV_WITHSTAND_DEFAULT_V = 3000.0


def allowed_resistance(
    ig_ka: float,
    grounding_type: str = TYPE_EFFECTIVE,
    gpr_limit_v: float = GPR_LIMIT_DEFAULT_V,
) -> float:
    """允许接地电阻（Ω）。

    有效接地：R ≤ 2000 / I_G（4.2.1-1），I_G 单位 A → 2000 / (ig_ka*1000)。
    4.2.1-1 第 2 款：符合 4.3.3 条时，地电位升高可提高至 5 kV
    → 传 gpr_limit_v=5000 就是 5000/I_G。
    非有效接地：先按 4 Ω（过渡口径）。
    """
    if ig_ka is None or ig_ka <= 0:
        raise ValueError("I_G 必须大于 0")
    if gpr_limit_v <= 0:
        raise ValueError("地电位升高限值必须大于 0")
    if grounding_type == TYPE_EFFECTIVE:
        return gpr_limit_v / (ig_ka * 1000.0)
    return INEFFECTIVE_LIMIT


@dataclass(frozen=True)
class LowVoltageCheck:
    """4.3.3-4-1) 低压反击校验：0.4 kV 绕组耐受 ≥ 1.4 × 地电位升高。"""

    gpr_v: float              # 接地网地电位升高 = I_G × R
    withstand_v: float        # 0.4 kV 绕组短时(1min)交流耐受电压
    required_v: float         # 1.4 × GPR

    @property
    def passed(self) -> bool:
        return self.withstand_v >= self.required_v

    @property
    def ratio(self) -> float:
        """需要 / 有 的倍数（≤1 才合格）。"""
        return self.required_v / self.withstand_v


def low_voltage_backflash(
    gpr_v: float,
    withstand_v: float = LV_WITHSTAND_DEFAULT_V,
) -> LowVoltageCheck:
    """4.3.3-4-1) 低压反击：0.4 kV 绕组短时(1min)交流耐受电压应比接地网地电位升高 40%。

        U_耐受 ≥ 1.4 × U_GPR
    """
    if gpr_v < 0 or withstand_v <= 0:
        raise ValueError("地电位升高 / 耐受电压必须正常")
    required = LV_BACKFLASH_MARGIN * gpr_v
    return LowVoltageCheck(gpr_v=float(gpr_v), withstand_v=float(withstand_v),
                           required_v=required)


def effective_gpr_cap(
    gpr_limit_v: float,
    withstand_v: float,
    margin: float = LV_BACKFLASH_MARGIN,
) -> float:
    """把 4.3.3-4-1) 的 0.4 kV 绕组耐受电压折成「算电阻时还要继续往下降」的目标（不是允许值）。

    ⚠️ 「允许值」仍然只是 2000/I_G 或 5000/I_G；低压反击**不控制允许值**，
    只让实际电阻继续往下降（例如离子接地极「换到合格就停」时用的目标）。
    - GPR ≤ 2000 V 不触发 4.3.3；
    - GPR > 2000 V 须满足 耐受 ≥ margin × GPR（margin=1.4）
    → 目标上限：若 耐受/margin ≤ 2000 就只能取 2000；否则 min(gpr_limit_v, 耐受/margin)
    """
    if gpr_limit_v <= 0 or withstand_v <= 0 or margin <= 0:
        raise ValueError("参数必须大于 0")
    lv_cap = withstand_v / margin
    if lv_cap <= GPR_LIMIT_DEFAULT_V:
        return min(gpr_limit_v, GPR_LIMIT_DEFAULT_V)
    return min(gpr_limit_v, lv_cap)


# --------------------------------------------------------------------------- #
# 2) 导体选型
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Sections:
    """热稳定算出来的最小截面（mm²）。"""

    lead_mm2: int   # 接地引下线（全量）
    grid_mm2: int   # 水平接地网（引下线的 75%）


def min_sections(ig_ka: float, t_e_s: float, c: float = C_STEEL) -> Sections:
    """附录 E.0.1：S_g ≥ (I_g/C)·√t_e，取到非整数向上取整。

    接地引下线按 I_G 全量；水平接地网取引下线面积的 75%（主人定的设计口径）。
    """
    if ig_ka <= 0:
        raise ValueError("I_G 必须大于 0")
    if t_e_s <= 0:
        raise ValueError("短路时间 t_e 必须大于 0")
    lead = int(math.ceil(ig_ka * 1000.0 / c * math.sqrt(t_e_s)))
    grid = int(math.ceil(GRID_SECTION_RATIO * lead))
    return Sections(lead_mm2=lead, grid_mm2=grid)


def corrosion_loss(years: float = DEFAULT_YEARS, rate: float = CORROSION_RATE) -> float:
    """设计使用年限内的腐蚀厚度损失（mm，总厚度）。"""
    if years < 0:
        raise ValueError("设计使用年限不能为负")
    return rate * years


@dataclass(frozen=True)
class FlatBar:
    """选中的扁钢（热镀锌扁钢）。"""

    width_mm: float      # b
    thick_mm: float      # t（安装时的名义厚度）
    area_mm2: float      # 毛截面 b·t
    net_area_mm2: float  # 扣掉腐蚀后的剩余截面 b·(t − ΔT)
    loss_mm: float       # 腐蚀厚度损失 ΔT
    required_mm2: int    # 要求的截面 S_网

    @property
    def label(self) -> str:
        return "%g×%g" % (self.width_mm, self.thick_mm)

    @property
    def equiv_diameter_m(self) -> float:
        """扁导体等效直径 d = b/2（表 A.0.1-3）。b 是 mm，换成 m。"""
        return self.width_mm / 2.0 / 1000.0


def select_flat_bar(
    required_mm2: float,
    years: float = DEFAULT_YEARS,
    sizes: Sequence[Tuple[float, float]] = FLAT_BARS,
    rate: float = CORROSION_RATE,
) -> FlatBar:
    """从常用扁钢里挑第一个「扣掉腐蚀后刚好够」的规格（按截面积从小到大）。

    判据：b·(t − ΔT) ≥ required_mm2，ΔT = rate × years。
    都够不上 → ValueError（说明表里没有更大的规格了）。
    """
    loss = corrosion_loss(years, rate)
    for b, t in sizes:
        net = b * (t - loss)
        if net >= required_mm2:
            return FlatBar(
                width_mm=float(b), thick_mm=float(t),
                area_mm2=float(b * t), net_area_mm2=net,
                loss_mm=loss, required_mm2=int(required_mm2),
            )
    raise ValueError(
        "没有满足要求的扁钢：需要 %.0f mm²（已扣腐蚀 %.2f mm）" % (required_mm2, loss)
    )


# --------------------------------------------------------------------------- #
# 3) 水平地网布置 + 附录 A.0.3 接地电阻
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class GridLayout:
    """边缘闭合的矩形水平地网布置（尺寸 m）。

    nx / sx —— 长边（L）方向的跨数 / 间距；ny / sy —— 短边（W）方向。
    沿长边方向布置的导体（每条长 L）有 ny+1 根；沿短边方向（每条长 W）有 nx+1 根。
    """

    length_m: float
    width_m: float
    nx: int
    ny: int
    sx_m: float
    sy_m: float
    area_m2: float
    perimeter_m: float
    total_length_m: float
    conductor_long: int   # 沿长边方向的导体根数（每条长 L）
    conductor_short: int  # 沿短边方向的导体根数（每条长 W）
    # —— 站房留边布置（station_layout 填；旧 grid_layout 保持 ()/0）——
    spans_x: Tuple[float, ...] = ()   # 长边方向逐跨长（左→右，m）
    spans_y: Tuple[float, ...] = ()   # 短边方向逐跨长（下→上，m）
    margin_x_m: float = 0.0           # 长边方向每侧留边（对称，m）
    margin_y_m: float = 0.0           # 短边方向每侧留边（对称，m）
    station_length_m: float = 0.0     # 站房外廓长
    station_width_m: float = 0.0      # 站房外廓宽
    corner_radius_m: float = 0.0      # 外缘四角倒圆半径（0=不倒角；station_layout 取 3 m）


def _spans(length_m: float, s_min: float = SPACING_MIN,
           s_max: float = SPACING_MAX) -> Tuple[int, float]:
    """一条边分几跨：先按 s_min 取整跨，再把零头摊开（s=L/n）。

    只有 s 会超过 s_max 时（短边 10~12m：1 跨会到 11m），分成 2 跨、两格摊开。
    """
    if length_m <= 0:
        raise ValueError("边长必须大于 0")
    n = max(1, int(math.floor(length_m / s_min)))
    s = length_m / n
    if s > s_max:
        n = 2
        s = length_m / n
    return n, s


def grid_layout(length_m: float, width_m: float,
                s_min: float = SPACING_MIN, s_max: float = SPACING_MAX) -> GridLayout:
    """矩形地网布置：四周填满，间距落在 [s_min, s_max]（短边边界特例摊成两格）。"""
    nx, sx = _spans(length_m, s_min, s_max)
    ny, sy = _spans(width_m, s_min, s_max)
    n_long = ny + 1     # 沿长边方向的导体根数（每条长 length_m）
    n_short = nx + 1    # 沿短边方向的导体根数（每条长 width_m）
    total = n_long * length_m + n_short * width_m
    return GridLayout(
        length_m=float(length_m), width_m=float(width_m),
        nx=nx, ny=ny, sx_m=sx, sy_m=sy,
        area_m2=length_m * width_m,
        perimeter_m=2.0 * (length_m + width_m),
        total_length_m=total,
        conductor_long=n_long, conductor_short=n_short,
    )


# --------------------------------------------------------------------------- #
# 站房留边布置（主人 2026-12-17 晚定）
#   ① 四周各留 0.5~1.0 m（同一方向两侧对称）→ 留成整米；
#      在可选的留边里取最大的（74 → 1.0，内净 72；53.8 → 0.9，内净 52）
#   ② 6 m 起铺：n = ⌊内净 / 6⌋，余数 r（0~5 m）按整米加（6 / 7 / 8 / 9 m）
#      ——大跨**对称着往两头放**（r=1/2 正中一跨；r=3/4/5 头尾各加），别堆一边
#   ③ 网格外缘 = 内净尺寸；面积、周长、导体总长都按内净算
# --------------------------------------------------------------------------- #
WALL_CLEARANCE_MIN = 0.5
WALL_CLEARANCE_MAX = 1.0


def wall_margin(dim_m: float, lo: float = WALL_CLEARANCE_MIN,
                hi: float = WALL_CLEARANCE_MAX) -> Tuple[float, float]:
    """选每侧留边 m（对称）：dim − 2m 留成整米；[lo, hi] 里取最大的 m。

    返回 (m, 内净整米)。例：74 → (1.0, 72)；53.8 → (0.9, 52)。
    """
    if dim_m <= 0:
        raise ValueError("站房尺寸必须大于 0")
    if lo < 0 or hi < lo:
        raise ValueError("留边范围不对")
    cands = []
    k_lo = int(math.ceil(dim_m - 2.0 * hi - 1e-9))
    k_hi = int(math.floor(dim_m - 2.0 * lo + 1e-9))
    for k in range(k_lo, k_hi + 1):
        m = (dim_m - k) / 2.0
        if lo - 1e-9 <= m <= hi + 1e-9:
            cands.append((m, k))
    if not cands:
        raise ValueError("%.3f m 在留边 %g~%g m 内凑不出整米" % (dim_m, lo, hi))
    m, inner = max(cands)
    return round(m, 3), float(inner)


def integer_spans(inner_m: float) -> Tuple[float, ...]:
    """内净（整米）→ 各跨长（m，整数）：6 m 起铺，余数**对称着往两头加**（别堆一边）。

    r=0 → 全 6；
    r=1 → 正中一跨 7；r=2 → 正中一跨 8；
    r=3 → 头 7 + 尾 8；r=4 → 头尾各 8；r=5 → 头 8 + 尾 9。
    「头/尾」= 右端/上端（spans 列表的两头）。内净 < 12 m 的袖珍尺寸：只 1 跨、照实取。
    """
    inner = int(round(inner_m))
    if inner <= 0:
        raise ValueError("内净尺寸必须大于 0")
    if inner < 12:
        return (float(inner),)
    n = inner // 6
    r = inner - 6 * n
    spans = [6.0] * n
    if r == 0:
        return tuple(spans)
    if r <= 2:
        # 单个加长：尽量放正中
        spans[n // 2] = 6.0 + r
    else:
        a = r // 2
        b = r - a
        spans[0] = 6.0 + a
        spans[-1] = 6.0 + b
    return tuple(spans)


def station_layout(length_m: float, width_m: float) -> GridLayout:
    """站房外廓 L×W（含围墙）→ 地网布置（留边 + 6 m 起铺 + 整米 7/8/9 跨）。

    网格外缘 = 内净（L−2m_x）×（W−2m_y）；留边对称、取 0.5~1.0 m 内能留成整米的最大值；
    大跨对称着放两头（r=3/4/5 头尾各加；r=1/2 正中一跨）—— 上面/下面、左/右各一个。
    """
    mx, L1 = wall_margin(float(length_m))
    my, W1 = wall_margin(float(width_m))
    sx_list = integer_spans(L1)
    sy_list = integer_spans(W1)
    nx, ny = len(sx_list), len(sy_list)
    n_long = ny + 1
    n_short = nx + 1
    total = n_long * L1 + n_short * W1
    # 外缘四角倒圆：半径 = 网孔(6 m)的一半 = 3 m（规范 4.3.2：不宜小于均压带间距的 1/2）
    # 面积/周长/导体总长按圆角算（只改 4 个角，内跨不受影响——内跨 ≥ 6 m > r = 3 m）
    if nx >= 2 and ny >= 2:
        rr = min(3.0, L1 / 2.0, W1 / 2.0)
        area = float(L1 * W1) - (4.0 - math.pi) * rr * rr
        perim = 2.0 * (L1 + W1) - 8.0 * rr + 2.0 * math.pi * rr
        total = total - 2.0 * rr * (4.0 - math.pi)
    else:
        rr = 0.0
        area = float(L1 * W1)
        perim = 2.0 * (L1 + W1)
    return GridLayout(
        length_m=float(L1), width_m=float(W1),
        nx=nx, ny=ny,
        sx_m=float(L1) / nx, sy_m=float(W1) / ny,
        area_m2=area,
        perimeter_m=perim,
        total_length_m=total,
        conductor_long=n_long, conductor_short=n_short,
        spans_x=sx_list, spans_y=sy_list,
        margin_x_m=mx, margin_y_m=my,
        station_length_m=float(length_m), station_width_m=float(width_m),
        corner_radius_m=rr,
    )


@dataclass(frozen=True)
class A03Result:
    """附录 A.0.3 的中间量 + 结果（Ω）。"""

    rho_soil: float      # 输入土壤电阻率
    season: float        # 季节系数
    rho_design: float    # 设计值 = rho_soil × season
    depth_m: float
    d_m: float           # 等效直径
    area_m2: float
    perimeter_m: float
    total_length_m: float
    B: float
    alpha: float
    R_e: float
    R_n: float


def resistance_a03(
    layout: GridLayout,
    rho: float,
    h_m: float = DEFAULT_DEPTH,
    width_mm: float = 50.0,
    season: float = 1.0,
) -> A03Result:
    """GB/T 50065-2011 附录 A.0.3：边缘闭合水平地网的工频接地电阻。

    rho 是实测（未计季节）土壤电阻率；内部用 ρ_设计 = rho × season 代入公式。
    width_mm 是扁钢宽度（mm），等效直径 d = b/2。
    """
    if rho <= 0:
        raise ValueError("土壤电阻率必须大于 0")
    if h_m <= 0:
        raise ValueError("埋深必须大于 0")
    if width_mm <= 0:
        raise ValueError("扁钢宽度必须大于 0")
    if season <= 0:
        raise ValueError("季节系数必须大于 0")

    S = layout.area_m2
    L0 = layout.perimeter_m
    L = layout.total_length_m
    d = width_mm / 2.0 / 1000.0
    rho_d = rho * season

    B = 1.0 / (1.0 + 4.6 * h_m / math.sqrt(S))
    alpha = (3.0 * math.log(L0 / math.sqrt(S)) - 0.2) * math.sqrt(S) / L0
    R_e = (0.213 * rho_d / math.sqrt(S) * (1.0 + B)
           + rho_d / (2.0 * math.pi * L) * (math.log(S / (9.0 * h_m * d)) - 5.0 * B))
    return A03Result(
        rho_soil=float(rho), season=float(season), rho_design=rho_d,
        depth_m=float(h_m), d_m=d, area_m2=S, perimeter_m=L0, total_length_m=L,
        B=B, alpha=alpha, R_e=R_e, R_n=alpha * R_e,
    )


# --------------------------------------------------------------------------- #
# 3b) 垂直接地极（热镀锌钢棒）+ 水平网合成
# --------------------------------------------------------------------------- #
def vertical_rod_resistance(
    rho: float,
    length_m: float = ROD_LENGTH_M,
    diameter_mm: float = ROD_DIAMETER_MM,
) -> float:
    """附录 A.0.1：单根垂直接地极工频接地电阻 R_v = ρ/(2πl)·(ln(8l/d) − 1)。

    rho 用设计值（ρ × 季节系数），与水平网同口径。l、d 单位 m。
    """
    if rho <= 0:
        raise ValueError("土壤电阻率必须大于 0")
    if length_m <= 0 or diameter_mm <= 0:
        raise ValueError("垂直接地极的长度 / 直径必须大于 0")
    d = diameter_mm / 1000.0
    return rho / (2.0 * math.pi * length_m) * (math.log(8.0 * length_m / d) - 1.0)


@dataclass(frozen=True)
class VerticalResult:
    """垂直接地极（热镀锌钢棒）与水平网的合成接地电阻。"""

    nodes: int            # 全站交点数 (nx+1)(ny+1)
    fill: float           # 填充率
    count: int            # 实际根数 = round(nodes·fill)
    length_m: float
    diameter_mm: float
    eta: float            # 利用系数 η（表 F.0.4；超 6 根取 0.65）
    rho_design: float
    R_rod: float          # 单根 R_v（A.0.1）
    R_vertical: float     # R_v / n
    R_horizontal: float   # 水平网 R_n
    R_parallel: float     # 两者并联（未计 η）
    R_total: float        # 并联 / η
    spacing_ok: bool      # 5.1.8：垂直接地极间距 ≥ 2×长度


def vertical_electrode_positions(
    layout: GridLayout,
    fill: float = DEFAULT_FILL,
    avoid: Tuple[Tuple[float, float], ...] = (),
) -> Tuple[Tuple[float, float], ...]:
    """选垂直接地极的落点（交点）：**中间优先**（主人 2026-12-17 晚改：挤到中间）。

    原来是边上优先（一圈圈往内），现在反过来：按「离网中心的距离」升序
    （中间 → 外圈），同距离按 (y, x) 排；跳过 avoid 里的打井位置（容差 1e-6 m）。
    count = round(交点总数 × fill)；避坑后不满 count 就挑到没有为止。
    """
    if not (0 < fill <= 1):
        raise ValueError("填充率必须在 (0, 1] 之间")
    nodes = _grid_node_positions(layout)
    if not nodes:
        return ()
    wanted = int(round(len(nodes) * fill))
    if wanted <= 0:
        return ()
    L, W = layout.length_m, layout.width_m
    av = [(float(p[0]), float(p[1])) for p in avoid]

    def _is_avoid(p):
        return any(abs(p[0] - a[0]) <= 1e-6 and abs(p[1] - a[1]) <= 1e-6 for a in av)

    cx, cy = L / 2.0, W / 2.0

    def _key(p):
        # 中间优先：离网中心近的先挑（原来按离边距离升序 = 边上优先）
        d2 = (p[0] - cx) ** 2 + (p[1] - cy) ** 2
        return (round(d2, 6), p[1], p[0])

    out = []
    for p in sorted(nodes, key=_key):
        if _is_avoid(p):
            continue
        out.append(p)
        if len(out) >= wanted:
            break
    return tuple(out)


def vertical_electrodes(
    layout: GridLayout,
    rho_design: float,
    r_horizontal: float,
    fill: float = DEFAULT_FILL,
    length_m: float = ROD_LENGTH_M,
    diameter_mm: float = ROD_DIAMETER_MM,
    eta: Optional[float] = None,
    avoid: Tuple[Tuple[float, float], ...] = (),
) -> VerticalResult:
    """垂直接地极：每个交点放，按填充率折根数；与水平网合成用 5.1.9。

    - 单根：附录 A.0.1  R_v = ρ/(2πl)·(ln(8l/d) − 1)
    - n 根与水平网合成（5.1.9 的并联式）：

          R = [(R_v/n)·R_h] / [(R_v/n) + R_h] · 1/η

      ⚠️ 规范 5.1.9 印的分母是「×」—— 那式子恒等于 1/η，物理上不通；
         只能是并联的「+」，这里按「+」算。
    - η：表 F.0.4「以水平接地极连接的垂直接地极」的冲击利用系数 η_i —— 2/3/4/6 根
      分别取 0.80/0.70/0.70/0.65（D/l=2 取每档较小值），**超过 6 根取 0.65**
      （主人 2026-12-16 明确）。传了 eta 就用传的，不传按根数查表。
    - 5.1.8 校核：垂直接地极的间距不应小于其长度的 2 倍 → spacing_ok。
    """
    if not (0 < fill <= 1):
        raise ValueError("填充率必须在 (0, 1] 之间")
    if r_horizontal <= 0:
        raise ValueError("水平网电阻必须大于 0")

    nodes = len(_grid_node_positions(layout))
    chosen = vertical_electrode_positions(layout, fill, avoid)
    count = len(chosen)
    if count <= 0:
        raise ValueError("按填充率算出来的垂直接地极根数是 0")
    if eta is None:
        eta = utilization_eta(count)
    if eta <= 0:
        raise ValueError("利用系数必须大于 0")

    r_rod = vertical_rod_resistance(rho_design, length_m, diameter_mm)
    r_vertical = r_rod / count
    r_parallel = r_vertical * r_horizontal / (r_vertical + r_horizontal)
    return VerticalResult(
        nodes=nodes, fill=fill, count=count, length_m=length_m,
        diameter_mm=diameter_mm, eta=eta, rho_design=rho_design,
        R_rod=r_rod, R_vertical=r_vertical, R_horizontal=r_horizontal,
        R_parallel=r_parallel, R_total=r_parallel / eta,
        spacing_ok=min(layout.sx_m, layout.sy_m) >= 2.0 * length_m,
    )


# --------------------------------------------------------------------------- #
# 3b-2) 离子接地极方案（主人 2026-12-16 晚加；2026-12-17 改成按「降阻率」）
# --------------------------------------------------------------------------- #
#: 单根降阻率默认 20%（主人 2026-12-16 晚定）：R_ion = R_normal·(1 − reduction)。
#: 之前写过「ρ=10 整根」= −90%（ION_RHO_OHM）——公开文献口径：3m 离子极半年后降阻约 50%，
#: 大网里效果更小；所以 ρ=10 只当**厂家极限档**参考，不当默认。
ION_DEFAULT_REDUCTION = 0.20
ION_RHO_OHM = 10.0          # 厂家极限档（ρ=10 整根 → −90%），只作对照


def ion_vertical_electrodes(
    layout: GridLayout,
    rho_normal: float,
    r_horizontal: float,
    reduction: float = ION_DEFAULT_REDUCTION,
    fill: float = DEFAULT_FILL,
    length_m: float = ROD_LENGTH_M,
    diameter_mm: float = ROD_DIAMETER_MM,
    eta: Optional[float] = None,
) -> VerticalResult:
    """离子接地极方案（全部换成离子极）：单根 R_ion = R_normal·(1 − reduction)。

    reduction = 单根降阻率（0~1），默认 20%。
    因为 R_v ∝ ρ，等价于把该根的 ρ 乘 (1 − reduction) 再用 A.0.1。
    """
    if not (0.0 <= reduction < 1.0):
        raise ValueError("降阻率必须在 [0, 1) 之间")
    rho_eff = rho_normal * (1.0 - reduction)
    return vertical_electrodes(layout, rho_eff, r_horizontal,
                               fill, length_m, diameter_mm, eta)


@dataclass(frozen=True)
class IonReplaceResult:
    """离子接地极方案：一根根把垂直接地极换成离子极（单根降阻率 reduction），
    换到合格就停；全换完还不合格 → 就全换完（replaced = total）。
    """

    total: int          # 垂直接地极总根数
    replaced: int       # 换成离子接地极的根数（停下来的地方）
    eta: float
    R_normal: float     # 普通单根（ρ = ρ设计）
    R_ion: float        # 离子单根 = R_normal·(1 − reduction)
    R_bank: float       # 混合后的垂直接地极组等效电阻
    R_horizontal: float
    R_parallel: float
    R_total: float
    allowed_ohm: float
    reduction: float = 0.0   # 单根降阻率

    @property
    def passed(self) -> bool:
        return self.R_total <= self.allowed_ohm


def ion_replace_until_pass(
    layout: GridLayout,
    rho_normal: float,
    r_horizontal: float,
    allowed_ohm: float,
    fill: float = DEFAULT_FILL,
    length_m: float = ROD_LENGTH_M,
    diameter_mm: float = ROD_DIAMETER_MM,
    reduction: float = ION_DEFAULT_REDUCTION,
) -> IonReplaceResult:
    """离子接地极方案：

    从 k=0 起，把垂直接地极**一根根**换成离子接地极
    （该根 R_ion = R_normal·(1 − reduction)，默认 reduction=20%），
    **换到 R_total ≤ allowed_ohm 就停下**；全换完还不满足 → **就全换完**。

    混合后垂直接地极组（n 根里 k 根离子）的等效电阻：
        1 / R_bank = (n − k)/R_normal + k/R_ion
    再与水平网按 5.1.9 合成：R = (R_bank ∥ R_h) / η（η 仍按总根数 n 查表）。
    """
    if not (0 < fill <= 1):
        raise ValueError("填充率必须在 (0, 1] 之间")
    if r_horizontal <= 0 or allowed_ohm <= 0 or rho_normal <= 0:
        raise ValueError("电阻参数必须大于 0")
    if not (0.0 <= reduction < 1.0):
        raise ValueError("降阻率必须在 [0, 1) 之间")

    n = int(round(len(_grid_node_positions(layout)) * fill))
    if n <= 0:
        raise ValueError("垂直接地极根数是 0")

    eta = utilization_eta(n)
    r_normal = vertical_rod_resistance(rho_normal, length_m, diameter_mm)
    r_ion = r_normal * (1.0 - reduction)

    def _make(k: int) -> IonReplaceResult:
        r_bank = 1.0 / ((n - k) / r_normal + k / r_ion)
        r_par = r_bank * r_horizontal / (r_bank + r_horizontal)
        return IonReplaceResult(
            total=n, replaced=k, eta=eta, R_normal=r_normal, R_ion=r_ion,
            R_bank=r_bank, R_horizontal=r_horizontal, R_parallel=r_par,
            R_total=r_par / eta, allowed_ohm=allowed_ohm, reduction=reduction,
        )

    for k in range(0, n + 1):
        res = _make(k)
        if res.R_total <= allowed_ohm:
            return res
    return _make(n)      # 全换完还不满足 → 全换完


# --------------------------------------------------------------------------- #
# 3c) 方法二：深钻接地极（双层土壤，附录 A.0.5）
# --------------------------------------------------------------------------- #
#: 深钻接地极（主人 2026-12-16 晚定）：井径 0.20 m；A.0.5 的 d 用内部接地极直径 0.05 m
DEEP_WELL_BORE_M = 0.20
DEEP_WELL_DIAMETER_M = 0.05
DEEP_WELL_MAX_DEPTH_M = 40.0
DEEP_WELL_DEPTH_STEP_M = 5.0
DEEP_WELL_SHORT_MARGIN_M = 8.0


def deep_well_depth(short_side_m: float) -> float:
    """深井深度：min(40, (短边 − 8)/2)，按 5 m 向下取整。"""
    raw = min(DEEP_WELL_MAX_DEPTH_M,
              (short_side_m - DEEP_WELL_SHORT_MARGIN_M) / 2.0)
    if raw < DEEP_WELL_DEPTH_STEP_M:
        raise ValueError("变电站短边 %.1f m 太短，算不出深井深度" % short_side_m)
    return float(math.floor(raw / DEEP_WELL_DEPTH_STEP_M) * DEEP_WELL_DEPTH_STEP_M)


@dataclass(frozen=True)
class DeepWellResistance:
    """附录 A.0.5-1~4：双层土壤里一根深埋垂直接地极的工频接地电阻。"""

    rho1: float
    rho2: float
    H_m: float
    depth_m: float
    diameter_m: float
    rho_a: float
    C: float
    R_well: float


def deep_well_resistance(
    rho1: float,
    rho2: float,
    H_m: float,
    depth_m: float,
    diameter_m: float = DEEP_WELL_DIAMETER_M,
) -> DeepWellResistance:
    """GB/T 50065-2011 附录 A.0.5：双层土壤中的深埋垂直接地极。

    上层土厚 H、电阻率 rho1；下层 rho2；井深 l；d = 内部接地极直径（0.05 m）。

        R = ρa/(2πl)·(ln(4l/d) + C)
        l ≤ H：ρa = ρ1
        l > H：ρa = ρ1ρ2 / [(H/l)(ρ2 − ρ1) + ρ1]
        C = Σ_{n≥1} kⁿ·ln[(2nH + l)/(2(n−1)H + l)]，k = (ρ2 − ρ1)/(ρ2 + ρ1)
    """
    if rho1 <= 0 or rho2 <= 0 or H_m <= 0 or depth_m <= 0 or diameter_m <= 0:
        raise ValueError("双层土壤参数必须大于 0")

    if depth_m <= H_m:
        rho_a = rho1
    else:
        rho_a = rho1 * rho2 / ((H_m / depth_m) * (rho2 - rho1) + rho1)

    k = (rho2 - rho1) / (rho2 + rho1)
    C = 0.0
    for n in range(1, 20001):
        term = (k ** n) * math.log((2.0 * n * H_m + depth_m)
                                   / (2.0 * (n - 1) * H_m + depth_m))
        C += term
        if abs(term) < 1e-16:
            break

    R = rho_a / (2.0 * math.pi * depth_m) * (math.log(4.0 * depth_m / diameter_m) + C)
    return DeepWellResistance(float(rho1), float(rho2), float(H_m), float(depth_m),
                              float(diameter_m), rho_a, C, R)


def _axis_positions(total_m: float, n: int, spans: Tuple[float, ...] = ()) -> list:
    """轴上的交点坐标：有逐跨 spans 就累加，否则按 n 等分。"""
    if spans:
        out = [0.0]
        for s in spans:
            out.append(out[-1] + float(s))
        return out
    return [total_m * i / n for i in range(n + 1)]


def _in_rounded_outline(x: float, y: float, layout: GridLayout) -> bool:
    """点是否在（圆角后的）地网外缘以内/上面。"""
    r = getattr(layout, "corner_radius_m", 0.0) or 0.0
    if r <= 0:
        return True
    L, W = layout.length_m, layout.width_m
    if x < r and y < r and (x - r) ** 2 + (y - r) ** 2 > r * r + 1e-12:
        return False
    if x > L - r and y < r and (x - (L - r)) ** 2 + (y - r) ** 2 > r * r + 1e-12:
        return False
    if x < r and y > W - r and (x - r) ** 2 + (y - (W - r)) ** 2 > r * r + 1e-12:
        return False
    if x > L - r and y > W - r and (x - (L - r)) ** 2 + (y - (W - r)) ** 2 > r * r + 1e-12:
        return False
    return True


def _grid_node_positions(layout: GridLayout) -> Tuple[Tuple[float, float], ...]:
    """地网交点坐标（按逐跨；圆角倒掉后 4 个角点不在网上 → 剔除）。"""
    xs = _axis_positions(layout.length_m, layout.nx, layout.spans_x)
    ys = _axis_positions(layout.width_m, layout.ny, layout.spans_y)
    return tuple((x, y) for x in xs for y in ys
                 if _in_rounded_outline(x, y, layout))


def place_deep_wells(layout: GridLayout, depth_m: float) -> Tuple[Tuple[float, float], ...]:
    """方法二井位：四角优先；井距 ≥ 2×井深；井位落在水平网交点上。

    规则（主人确认的算法）：四角先占 → 每一口新井在「离已选井都 ≥ 2l」的
    水平网交点里挑「离已选井最近的那个距离」最大的（最远点贪心），直到放不下。
    """
    if depth_m <= 0:
        raise ValueError("井深必须大于 0")
    nodes = _grid_node_positions(layout)
    # 四角优先：取离 4 个角最近的交点（倒圆后原角点不在网上 → 落到最近的交点）
    L, W = layout.length_m, layout.width_m
    chosen = []
    for cx, cy in ((0.0, 0.0), (L, 0.0), (0.0, W), (L, W)):
        p = min(nodes, key=lambda q: (math.hypot(q[0] - cx, q[1] - cy), q[0], q[1]))
        if p not in chosen:
            chosen.append(p)
    sep = 2.0 * depth_m
    while True:
        best = None
        best_d = -1.0
        for p in nodes:
            dmin = min(math.hypot(p[0] - c[0], p[1] - c[1]) for c in chosen)
            if dmin >= sep and dmin > best_d:
                best, best_d = p, dmin
        if best is None:
            break
        chosen.append(best)
    return tuple(chosen)


@dataclass(frozen=True)
class DeepWellSystem:
    """方法二：深钻接地极（A.0.5）与主网（方法一结果）按 5.1.9 式合成。"""

    depth_m: float
    diameter_m: float
    rho1: float
    rho2: float
    H_m: float
    count: int
    positions: Tuple[Tuple[float, float], ...]
    eta: float
    rho_a: float
    C: float
    R_well: float          # 单根深井（A.0.5）
    R_vertical: float      # R_well / n
    R_main: float          # 主网（方法一的结果）
    R_parallel: float      # 并联（未计 η）
    R_total: float         # 并联 / η


def deep_well_system(
    layout: GridLayout,
    rho1: float,
    rho2: float,
    H_m: float,
    r_main: float,
    diameter_m: float = DEEP_WELL_DIAMETER_M,
    depth_m: Optional[float] = None,
    eta: Optional[float] = None,
    count: Optional[int] = None,
    physical: bool = False,
) -> DeepWellSystem:
    """方法二：深井接地极（A.0.5）与主网并联 —— 按 5.1.9 式。

    - 井深默认按短边算：`deep_well_depth(min(长, 宽))`
    - 井位：`place_deep_wells`（四角优先、井距 ≥ 2×井深、落交点）
    - count：只用井位序列里的**前 count 口**（默认全放）。
      主人定的比选：n = 1..N 逐个算（见 `deep_well_options`），挑 R_total 最小的
    - n 口井：η 不传就按表 F.0.4 查（n=1 → 1.0；n=5 → 6 根档 → 0.65）
    - 合成（主人确认按 5.1.9 的走法，η 打在并联之后）：

          R = [ (R_well/n)·R_main / ((R_well/n) + R_main) ] × 1/η

    - rho1 用土层电阻率原值（深井不计季节系数，主人定的）
    - **physical=True → 方法五 物理降阻**：井的土壤电阻率整个当 10 Ω·m 算
      （两层参数不再用）；只在方法二（深井）选中后才有这个选项
    """
    if r_main <= 0:
        raise ValueError("主网电阻必须大于 0")
    if depth_m is None:
        depth_m = deep_well_depth(min(layout.length_m, layout.width_m))

    all_positions = place_deep_wells(layout, depth_m)
    total = len(all_positions)
    if count is None:
        count = total
    if not (1 <= count <= total):
        raise ValueError("井数必须在 1..%d 之间" % total)
    positions = all_positions[:count]

    if physical:
        res = physical_well_resistance(depth_m, diameter_m)
        rho1_used = rho2_used = PHYSICAL_RHO_OHM
        h_used = depth_m
    else:
        res = deep_well_resistance(rho1, rho2, H_m, depth_m, diameter_m)
        rho1_used, rho2_used, h_used = float(rho1), float(rho2), float(H_m)
    if eta is None:
        eta = utilization_eta(count)
    r_vertical = res.R_well / count
    r_parallel = r_vertical * r_main / (r_vertical + r_main)
    return DeepWellSystem(
        depth_m=depth_m, diameter_m=diameter_m, rho1=rho1_used,
        rho2=rho2_used, H_m=h_used, count=count, positions=positions,
        eta=eta, rho_a=res.rho_a, C=res.C, R_well=res.R_well,
        R_vertical=r_vertical, R_main=float(r_main),
        R_parallel=r_parallel, R_total=r_parallel / eta,
    )


def deep_well_options(
    layout: GridLayout,
    rho1: float,
    rho2: float,
    H_m: float,
    r_main: float,
    diameter_m: float = DEEP_WELL_DIAMETER_M,
    depth_m: Optional[float] = None,
    physical: bool = False,
) -> Tuple[DeepWellSystem, ...]:
    """主人定的比选：井数 n = 1,2,…,N（N=能放下的井数，150×100 时是 5）逐个算。

    每一条都取井位序列的前 n 口；返回的元组按 n 升序，页面自己挑 R_total 最小。
    physical=True → 方法五 物理降阻（井的电阻率整个当 10 Ω·m）。
    """
    if depth_m is None:
        depth_m = deep_well_depth(min(layout.length_m, layout.width_m))
    total = len(place_deep_wells(layout, depth_m))
    return tuple(
        deep_well_system(layout, rho1, rho2, H_m, r_main,
                         diameter_m, depth_m, None, n, physical)
        for n in range(1, total + 1)
    )


def best_deep_well(
    layout: GridLayout,
    rho1: float,
    rho2: float,
    H_m: float,
    r_main: float,
    diameter_m: float = DEEP_WELL_DIAMETER_M,
    depth_m: Optional[float] = None,
    physical: bool = False,
) -> DeepWellSystem:
    """1..N 逐个算完，取 R_total 最小的那条（并列取井数少的）。"""
    return min(deep_well_options(layout, rho1, rho2, H_m, r_main, diameter_m,
                                  depth_m, physical),
               key=lambda s: (s.R_total, s.count))


def deep_wells_until(
    layout: GridLayout,
    rho1: float,
    rho2: float,
    H_m: float,
    r_main: float,
    target_ohm: float,
    diameter_m: float = DEEP_WELL_DIAMETER_M,
    depth_m: Optional[float] = None,
    physical: bool = False,
) -> DeepWellSystem:
    """打够就停：从 n=1 起逐口加井，第一个 R_total ≤ target_ohm 的 n 就停。

    一口口往下打，够了就不打了。全打完（N 口）还不够就全打完。
    （不是把 1..N 全部算完再挑最小的 —— 那是「一次打满」。）
    """
    if target_ohm <= 0:
        raise ValueError("目标电阻必须大于 0")
    options = deep_well_options(layout, rho1, rho2, H_m, r_main,
                                diameter_m, depth_m, physical)
    for opt in options:
        if opt.R_total <= target_ohm:
            return opt
    return options[-1]


# --------------------------------------------------------------------------- #
# 3d) 方法三：与就近光伏地网相连（直接并联）
# --------------------------------------------------------------------------- #
#: 方法三（主人 2026-12-16 晚定）：勾选「与就近光伏地网相连」→ 直接并一个地网。
#: 默认 4 Ω（做成输入）；不计遮蔽系数（η=1）、不计连接线电阻（一般 20~100 m）；
#: 接出去的根数按 6 根考虑（只记着，不参与电阻计算）。
NEAR_GRID_DEFAULT_OHM = 4.0
NEAR_GRID_CONDUCTORS = 6


@dataclass(frozen=True)
class NearbyGridResult:
    """方法三：与就近光伏地网直接并联的结果。"""

    R_main: float
    R_near: float
    conductors: int
    R_total: float


def nearby_grid_parallel(
    r_main: float,
    r_near: float = NEAR_GRID_DEFAULT_OHM,
    conductors: int = NEAR_GRID_CONDUCTORS,
) -> NearbyGridResult:
    """方法三：与就近光伏地网**直接并联**（不计遮蔽系数、不计连接线电阻）。

        R = R_main · R_near / (R_main + R_near)

    - r_near 默认 4 Ω，页面做成输入
    - conductors = 6（接出去的根数；只作记录/出图，不参与电阻计算）
    """
    if r_main <= 0:
        raise ValueError("主网电阻必须大于 0")
    if r_near <= 0:
        raise ValueError("就近地网的接地电阻必须大于 0")
    if conductors <= 0:
        raise ValueError("连接根数必须大于 0")
    return NearbyGridResult(
        R_main=float(r_main), R_near=float(r_near), conductors=int(conductors),
        R_total=r_main * r_near / (r_main + r_near),
    )


# --------------------------------------------------------------------------- #
# 3e) 方法五：物理降阻（只在方法二 深井 被选中后可选）
# --------------------------------------------------------------------------- #
#: 方法五（主人 2026-12-16 晚定）：把井的土壤电阻率**整个当 10 Ω·m** 算。
#: 物理降阻只有在方法二（深井接地极）选中之后才能选 —— 页面负责 disable，
#: 内核这边就是 `deep_well_system(..., physical=True)` / `deep_well_options(..., physical=True)`。
PHYSICAL_RHO_OHM = 10.0


def physical_well_resistance(
    depth_m: float,
    diameter_m: float = DEEP_WELL_DIAMETER_M,
) -> DeepWellResistance:
    """方法五 物理降阻：深井周围土壤电阻率**整个按 10 Ω·m** 算。

    两层都换成 10 → 均匀土壤：ρa = 10，k = 0 → C = 0，
        R = 10/(2πl)·ln(4l/d)
    """
    return deep_well_resistance(PHYSICAL_RHO_OHM, PHYSICAL_RHO_OHM,
                                depth_m, depth_m, diameter_m)


# --------------------------------------------------------------------------- #
# 4) 一条龙：算到「合不合格」
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class DesignResult:
    """接地设计一次算完的结果（给页面用）。"""

    allowed_ohm: float
    sections: Sections
    bar: FlatBar
    layout: GridLayout
    grid: A03Result
    vertical: Optional[VerticalResult] = None
    ion: Optional[IonReplaceResult] = None

    @property
    def resistance_ohm(self) -> float:
        """最终接地电阻：有垂直接地极取合成值，没有就取水平网 R_n。"""
        if self.vertical is not None:
            return self.vertical.R_total
        return self.grid.R_n

    @property
    def passed(self) -> bool:
        return self.resistance_ohm <= self.allowed_ohm

    @property
    def ratio(self) -> float:
        """最终电阻 / R_允许 —— ≤1 合格；>1 就是超了几倍。"""
        return self.resistance_ohm / self.allowed_ohm


def evaluate(
    ig_ka: float,
    grounding_type: str = TYPE_EFFECTIVE,
    t_e_s: float = 1.0,
    years: float = DEFAULT_YEARS,
    length_m: float = 150.0,
    width_m: float = 100.0,
    rho: float = 100.0,
    season: float = 1.0,
    h_m: float = DEFAULT_DEPTH,
    sizes: Sequence[Tuple[float, float]] = FLAT_BARS,
    with_rods: bool = True,
    fill: float = DEFAULT_FILL,
    rod_length_m: float = ROD_LENGTH_M,
    rod_diameter_mm: float = ROD_DIAMETER_MM,
    eta: Optional[float] = None,
    ionic: bool = False,
    ion_reduction: float = ION_DEFAULT_REDUCTION,
) -> DesignResult:
    """完整链路：允许值 → 热稳定截面 → 选扁钢 → 布网 → A.0.3 → 垂直接地极 → 比大小。

    with_rods=False 只看水平网（A.0.3 的 R_n）；默认 True 就把 3 m 钢棒按
    填充率加到全站每个交点，再与水平网合成（5.1.9）。η 不传就按表 F.0.4
    查根数档（超 6 根 → 0.65）。

    ionic=True → **离子接地极方案**：把垂直接地极一根根换成离子极
    （单根 R_ion = R_normal·(1 − ion_reduction)，默认降阻率 20%）；
    **换到 R_total ≤ 允许值就停**；全换完还不满足 → 就全换完。停在几根看 `res.ion.replaced`。
    """
    allowed = allowed_resistance(ig_ka, grounding_type)
    secs = min_sections(ig_ka, t_e_s)
    bar = select_flat_bar(secs.grid_mm2, years, sizes)
    layout = grid_layout(length_m, width_m)
    grid = resistance_a03(layout, rho, h_m, bar.width_mm, season)
    vertical = None
    ion_plan = None
    if with_rods:
        if ionic:
            ion_plan = ion_replace_until_pass(
                layout, grid.rho_design, grid.R_n, allowed,
                fill, rod_length_m, rod_diameter_mm, ion_reduction,
            )
            vertical = VerticalResult(
                nodes=(layout.nx + 1) * (layout.ny + 1), fill=fill,
                count=ion_plan.total, length_m=rod_length_m,
                diameter_mm=rod_diameter_mm, eta=ion_plan.eta,
                rho_design=grid.rho_design, R_rod=ion_plan.R_normal,
                R_vertical=ion_plan.R_bank, R_horizontal=grid.R_n,
                R_parallel=ion_plan.R_parallel, R_total=ion_plan.R_total,
                spacing_ok=min(layout.sx_m, layout.sy_m) >= 2.0 * rod_length_m,
            )
        else:
            vertical = vertical_electrodes(
                layout, grid.rho_design, grid.R_n,
                fill, rod_length_m, rod_diameter_mm, eta,
            )
    return DesignResult(allowed, secs, bar, layout, grid, vertical, ion_plan)
