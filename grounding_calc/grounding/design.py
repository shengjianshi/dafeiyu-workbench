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
    """
    if count <= 0:
        raise ValueError("根数必须大于 0")
    for k, v in ETA_BY_COUNT:
        if count <= k:
            return v
    return UTILIZATION_ETA


# --------------------------------------------------------------------------- #
# 1) 允许接地电阻
# --------------------------------------------------------------------------- #
def allowed_resistance(ig_ka: float, grounding_type: str = TYPE_EFFECTIVE) -> float:
    """允许接地电阻（Ω）。

    有效接地：R ≤ 2000 / I_G（4.2.1-1），I_G 单位 A → 2000 / (ig_ka*1000)。
    非有效接地：先按 4 Ω（过渡口径）。
    """
    if ig_ka is None or ig_ka <= 0:
        raise ValueError("I_G 必须大于 0")
    if grounding_type == TYPE_EFFECTIVE:
        return 2000.0 / (ig_ka * 1000.0)
    return INEFFECTIVE_LIMIT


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


def vertical_electrodes(
    layout: GridLayout,
    rho_design: float,
    r_horizontal: float,
    fill: float = DEFAULT_FILL,
    length_m: float = ROD_LENGTH_M,
    diameter_mm: float = ROD_DIAMETER_MM,
    eta: Optional[float] = None,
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

    nodes = (layout.nx + 1) * (layout.ny + 1)
    count = int(round(nodes * fill))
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
) -> DesignResult:
    """完整链路：允许值 → 热稳定截面 → 选扁钢 → 布网 → A.0.3 → 垂直接地极 → 比大小。

    with_rods=False 只看水平网（A.0.3 的 R_n）；默认 True 就把 3 m 钢棒按
    填充率加到全站每个交点，再与水平网合成（5.1.9）。η 不传就按表 F.0.4
    查根数档（超 6 根 → 0.65）。
    """
    allowed = allowed_resistance(ig_ka, grounding_type)
    secs = min_sections(ig_ka, t_e_s)
    bar = select_flat_bar(secs.grid_mm2, years, sizes)
    layout = grid_layout(length_m, width_m)
    grid = resistance_a03(layout, rho, h_m, bar.width_mm, season)
    vertical = None
    if with_rods:
        vertical = vertical_electrodes(
            layout, grid.rho_design, grid.R_n,
            fill, rod_length_m, rod_diameter_mm, eta,
        )
    return DesignResult(allowed, secs, bar, layout, grid, vertical)
