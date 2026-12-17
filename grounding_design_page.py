# -*- coding: utf-8 -*-
"""「接地设计」页面（GB/T 50065-2011）。

左：参数（可滚动）
    - 入地电流 I_G / 接地方式（从「入地电流计算」导出的 grounding_design_ig.json 读）
    - 站址：长、宽、土壤电阻率、季节系数、埋深
    - 热稳定：短路时间 t_e、设计年限
    - 降阻措施：深井接地极、物理降阻、就近光伏地网、离子接地极、加绝缘表层
右：结果
    - 允许接地电阻、热稳定截面与扁钢选型、地网布置
    - 接地电阻链（水平网 → 方法一 → 深井 → 就近地网）
    - 接触/跨步电位差（4.2.2 允许值 + 附录 D 计算）
    - 合格/不合格横幅 + 提示
下：接地网平面示意预览（GridPreview）
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QMessageBox, QProgressDialog, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from grounding import design as gd
from grounding.touch_step import (
    DEFAULT_SURFACE_RHO, INSULATION_HINT, SURFACE_RHO_INSULATED,
    local_dense_touch_estimate, touch_step_calc,
)
from grounding_page import _STYLE
from ui_widgets import SelectAllDoubleSpin


class _NoWheelDoubleSpin(SelectAllDoubleSpin):
    """输入框不响应鼠标滚轮，避免滚动页面时误改数值。"""

    def wheelEvent(self, event):                # noqa: N802 (Qt 命名)
        event.ignore()


def _span_summary(spans) -> str:
    """跨长序列 → '6 m×6 + 8 m×2' 摘要。"""
    cnt = {}
    for s in spans:
        k = round(float(s), 3)
        cnt[k] = cnt.get(k, 0) + 1
    return " + ".join("%g m×%d" % (k, cnt[k]) for k in sorted(cnt))


def _draw_rod_symbol(p, x: float, y: float, r: float = 5.5) -> None:
    """垂直接地极符号（主人给的图）：一个圆，里面两条 45° 对角线（X）。"""
    p.setPen(QPen(QColor("#C0504D"), 1.1))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(x, y), r, r)
    d = r / math.sqrt(2.0)
    p.drawLine(QPointF(x - d, y - d), QPointF(x + d, y + d))
    p.drawLine(QPointF(x - d, y + d), QPointF(x + d, y - d))


class GridPreview(QWidget):
    """接地网平面示意：水平接地网 + 垂直接地极 + 深井位置。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(240)
        self._layout = None
        self._deep = ()
        self._has_rods = True
        self._rods = None

    def set_data(self, layout, deep=(), has_rods: bool = True, rods=None) -> None:
        self._layout = layout
        self._deep = tuple(deep)
        self._has_rods = has_rods
        self._rods = None if rods is None else tuple(rods)
        self.update()

    def paintEvent(self, event):                # noqa: N802 (Qt 命名)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#FFFFFF"))
        g = self._layout
        if g is None:
            p.setPen(QColor("#8FAFAC"))
            p.drawText(self.rect(), Qt.AlignCenter, "（填好参数后，这里画接地网平面示意）")
            return

        L, W = g.length_m, g.width_m
        left, right, top, bottom = 56, 30, 34, 44
        avail_w = max(1.0, w - left - right)
        avail_h = max(1.0, h - top - bottom)
        sc = min(avail_w / L, avail_h / W)
        ox = left + (avail_w - L * sc) / 2.0
        oy = top + (avail_h - W * sc) / 2.0

        # 标题
        p.setPen(QColor("#1B3A38"))
        f = p.font(); f.setFamily("Microsoft YaHei UI")
        f.setPointSizeF(10.0); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(8, 4, w - 16, 20), int(Qt.AlignLeft | Qt.AlignVCenter),
                   "接地网平面示意 · 内净 %g×%g m · %d×%d 跨 · 长 %s ｜ 宽 %s ｜ 留边 %g/%g m"
                   % (L, W, g.nx, g.ny, _span_summary(g.spans_x or (g.sx_m,) * g.nx),
                      _span_summary(g.spans_y or (g.sy_m,) * g.ny),
                      g.margin_x_m, g.margin_y_m))
        f.setBold(False); f.setPointSizeF(8.5); p.setFont(f)

        # 逐跨坐标（左→右、下→上）
        xs = [0.0]
        for s in (g.spans_x or (L / g.nx,) * g.nx):
            xs.append(xs[-1] + s)
        ys = [0.0]
        for s in (g.spans_y or (W / g.ny,) * g.ny):
            ys.append(ys[-1] + s)

        # 外框（圆角 R=r）+ 围墙（虚线，四周留边）
        rect = QRectF(ox, oy, L * sc, W * sc)
        rr = float(getattr(g, "corner_radius_m", 0.0) or 0.0)
        p.setPen(QPen(QColor("#1B3A38"), 1.2))
        if rr > 0:
            path = QPainterPath()
            path.addRoundedRect(rect, rr * sc, rr * sc)
            p.drawPath(path)
        else:
            p.drawRect(rect)
        if g.margin_x_m > 0 or g.margin_y_m > 0:
            p.setPen(QPen(QColor("#C7A76B"), 1.0, Qt.DashLine))
            p.drawRect(QRectF(ox - g.margin_x_m * sc, oy - g.margin_y_m * sc,
                              (L + 2.0 * g.margin_x_m) * sc,
                              (W + 2.0 * g.margin_y_m) * sc))

        # 水平接地网线（按逐跨坐标；倒角后外缘走圆角路径，只画内部线）
        p.setPen(QPen(QColor("#2E8B57"), 1.0))
        xloop = xs[1:-1] if rr > 0 else xs
        yloop = ys[1:-1] if rr > 0 else ys
        for xv in xloop:
            x = ox + xv * sc
            p.drawLine(QPointF(x, oy), QPointF(x, oy + W * sc))
        for yv in yloop:
            y = oy + (W - yv) * sc
            p.drawLine(QPointF(ox, y), QPointF(ox + L * sc, y))

        # 垂直接地极：圆 + X 符号（只画选中的交点：边上优先，避开井位）
        if self._has_rods and g.nx * g.ny <= 2000:
            pts = self._rods if self._rods is not None else [
                (xv, yv) for xv in xs for yv in ys]
            for xw, yw in pts:
                _draw_rod_symbol(p, ox + xw * sc, oy + (W - yw) * sc, 5.5)

        # 深井（红圈 + 编号）
        if self._deep:
            p.setPen(QPen(QColor("#D62728"), 2.0))
            p.setBrush(QColor(214, 39, 40, 50))
            f.setPointSizeF(8.0); f.setBold(True); p.setFont(f)
            for idx, (xw, yw) in enumerate(self._deep, 1):
                x = ox + xw * sc
                y = oy + (W - yw) * sc
                p.drawEllipse(QPointF(x, y), 6.0, 6.0)
                p.setPen(QColor("#A00000"))
                p.drawText(QRectF(x - 22, y - 24, 44, 16),
                           int(Qt.AlignCenter), "井%d" % idx)
                p.setPen(QPen(QColor("#D62728"), 2.0))

        # 图例（右下）
        f.setPointSizeF(8.0); f.setBold(False); p.setFont(f)
        ly = h - 30
        p.setPen(QPen(QColor("#2E8B57"), 1.5))
        p.drawLine(QPointF(w - 330, ly), QPointF(w - 300, ly))
        p.setPen(QColor("#477C79"))
        p.drawText(QPointF(w - 294, ly + 4), "水平接地网")
        if self._has_rods:
            _draw_rod_symbol(p, w - 203, ly, 5.0)
            p.setPen(QColor("#477C79"))
            p.drawText(QPointF(w - 193, ly + 4), "垂直接地极(85%)")
        if self._deep:
            p.setPen(QPen(QColor("#D62728"), 2.0))
            p.drawEllipse(QPointF(w - 70, ly), 5.0, 5.0)
            p.setPen(QColor("#477C79"))
            p.drawText(QPointF(w - 60, ly + 4), "深井")

        # 尺寸标注（下边 L / 左边 W）
        p.setPen(QColor("#6F8F8C"))
        p.drawText(QRectF(ox, oy + W * sc + 4, L * sc, 18), int(Qt.AlignCenter),
                   "%g m" % L)
        p.save()
        # 宽度标注贴着网格左边放（原来固定在窗口最左边 x=14，离网格太远）
        p.translate(max(8.0, ox - 20.0), oy + W * sc / 2.0)
        p.rotate(-90)
        p.drawText(QRectF(-60, -10, 120, 18), int(Qt.AlignCenter), "%g m" % W)
        p.restore()


class GroundingDesignPage(QWidget):
    closed = pyqtSignal()
    spoke = pyqtSignal(str)
    working = pyqtSignal()
    computed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("groundingPage")
        self.setStyleSheet(_STYLE)
        self._last = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._recompute)
        self._build()
        # 默认算例（主人 2026-12-17 定）：ρ=450、K季=1.4、I_G=4.11 kA、74×53、有效接地、h=2.2 m
        # 不再在启动时自动读 JSON 覆盖默认值 —— 要导入最新 I_G 点「从入地电流读取」
        self.ig_src.setText("默认算例：I_G 4.1100 kA · 有效接地（「从入地电流读取」可导入最新值）")
        self._on_toggle()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 8, 20, 12)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel("接地设计")
        title.setObjectName("panelTitle")
        sub = QLabel("GB/T 50065-2011 · 允许值 · 地网 · 降阻措施 · 接触/跨步")
        sub.setObjectName("panelSub")
        sub.setContentsMargins(0, 7, 0, 0)
        self.chk_gpr = QCheckBox("提高地电位到 5000 V")
        self.chk_gpr.setToolTip("4.2.1-1 第2款：符合 4.3.3 条时，接地网地电位升高可提高至 5 kV")
        uw_lab = QLabel("0.4kV 耐压")
        uw_lab.setObjectName("gField")
        self.uw_spin = self._spin(100, 50000, 3000, " V", 0)
        self.uw_spin.setToolTip("站用变 0.4 kV 绕组短时(1min)交流耐受电压（4.3.3-4-1）")
        self.read_ig_btn = QPushButton("从入地电流读取")
        self.read_ig_btn.setObjectName("gTool")
        self.read_ig_btn.setCursor(Qt.PointingHandCursor)
        self.read_ig_btn.clicked.connect(lambda: self._load_ig())
        self.export_btn = QPushButton("导出计算书")
        self.export_btn.setObjectName("gTool")
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.clicked.connect(self._export_book)
        self.cad_btn = QPushButton("导出接地图")
        self.cad_btn.setObjectName("gTool")
        self.cad_btn.setCursor(Qt.PointingHandCursor)
        self.cad_btn.setToolTip("按当前算例出接地网平面图（DXF，存桌面）")
        self.cad_btn.clicked.connect(self._export_cad)
        back = QPushButton("退出")
        back.setObjectName("backBtn")
        back.setFixedSize(86, 32)
        back.setCursor(Qt.PointingHandCursor)
        back.clicked.connect(self.closed.emit)
        head.addWidget(title)
        head.addWidget(sub)
        head.addStretch(1)
        head.addWidget(self.chk_gpr)
        head.addWidget(uw_lab)
        head.addWidget(self.uw_spin)
        head.addWidget(self.read_ig_btn)
        head.addWidget(self.export_btn)
        head.addWidget(self.cad_btn)
        head.addWidget(back)
        root.addLayout(head)

        self.uw_spin.valueChanged.connect(self._queue)
        self.chk_gpr.stateChanged.connect(self._on_toggle)

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_params(), 0)
        body.addWidget(self._build_result(), 1)
        root.addLayout(body, 1)

        # 底部：接地网平面示意
        pf = QFrame()
        pf.setObjectName("gCard")
        pl = QVBoxLayout(pf)
        pl.setContentsMargins(14, 8, 14, 10)
        pl.setSpacing(4)
        cap = QLabel("接地网平面示意（预览）")
        cap.setObjectName("gSection")
        pl.addWidget(cap)
        self.preview = GridPreview()
        pl.addWidget(self.preview, 1)
        root.addWidget(pf, 1)

    # ------------------------------------------------------------------
    def _build_params(self) -> QWidget:
        card = QFrame()
        card.setObjectName("gCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(5)

        lay.addWidget(self._section("入地电流"))
        self.ig_spin = self._spin(0.01, 500.0, 4.11, " kA", 4)
        lay.addLayout(self._row("I_G", self.ig_spin))
        self.gt_combo = QComboBox()
        self.gt_combo.addItems(["有效接地", "非有效接地"])
        self._style_combo_popup(self.gt_combo)
        self.gt_combo.setToolTip("有效接地：R ≤ 2000/I_G（符合 4.3.3 可放宽到 5000 V）\n"
                                 "非有效接地（不接地 / 谐振 / 高电阻）：先按 R ≤ 4 Ω")
        lay.addLayout(self._row("接地方式", self.gt_combo))
        self.ig_src = QLabel("")
        self.ig_src.setObjectName("gNote")
        self.ig_src.setWordWrap(True)
        lay.addWidget(self.ig_src)

        lay.addWidget(self._section("站址与土壤"))
        self.len_spin = self._spin(10, 2000, 74, " m", 1)
        self.wid_spin = self._spin(10, 2000, 53, " m", 1)
        self.rho_spin = self._spin(1, 20000, 450, " Ω·m", 1)
        self.season_spin = self._spin(0.5, 5.0, 1.4, "", 2)
        self.h_spin = self._spin(0.3, 5.0, 2.2, " m", 2)
        lay.addLayout(self._row("变电站长", self.len_spin))
        lay.addLayout(self._row("变电站宽", self.wid_spin))
        lay.addLayout(self._row("土壤电阻率 ρ", self.rho_spin))
        lay.addLayout(self._row("季节系数", self.season_spin))
        lay.addLayout(self._row("埋深 h", self.h_spin))

        lay.addWidget(self._section("热稳定 / 选型"))
        self.te_spin = self._spin(0.05, 10.0, 1.0, " s", 2)
        self.years_spin = self._spin(1, 100, 40, " a", 0)
        lay.addLayout(self._row("短路时间 t_e", self.te_spin))
        lay.addLayout(self._row("设计年限", self.years_spin))

        lay.addWidget(self._section("降阻措施（可多选）"))
        self.chk_deep = QCheckBox("深井接地极（方法二）")
        self.h2_spin = self._spin(1, 200, 10, " m", 1)
        self.rho2_spin = self._spin(1, 20000, 30, " Ω·m", 1)
        lay.addWidget(self.chk_deep)
        lay.addLayout(self._row("上层土厚 H", self.h2_spin))
        lay.addLayout(self._row("下层 ρ₂", self.rho2_spin))

        self.chk_physical = QCheckBox("物理降阻（深井选中后可选 · ρ=10）")
        lay.addWidget(self.chk_physical)

        self.chk_near = QCheckBox("与就近光伏地网相连（方法三）")
        self.rnear_spin = self._spin(0.1, 100, 4.0, " Ω", 2)
        lay.addWidget(self.chk_near)
        lay.addLayout(self._row("地网电阻 R邻", self.rnear_spin))

        self.chk_ion = QCheckBox("离子接地极（替换垂直接地极）")
        self.ion_rate_spin = self._spin(0, 95, 20, " %", 1)
        lay.addWidget(self.chk_ion)
        lay.addLayout(self._row("单根降阻率", self.ion_rate_spin))

        self.chk_surface = QCheckBox("加绝缘表层（碎石/沥青/绝缘水泥）")
        self.chk_surface.setToolTip("ρ_s=5000 Ω·m，按附录 C 算 C_s")
        lay.addWidget(self.chk_surface)
        self.thick_combo = QComboBox()
        for _hs in (0.1, 0.2, 0.3):
            self.thick_combo.addItem("%.1f m" % _hs, _hs)
        self._style_combo_popup(self.thick_combo)
        self.thick_combo.setToolTip("高阻表层厚度 h_s：0.1 / 0.2 / 0.3 m，影响 C_s")
        lay.addLayout(self._row("表层厚度 h_s", self.thick_combo))

        self.chk_local = QCheckBox("局部加密：0.8 m 高、1 m 方格（粗估）")
        self.chk_local.setToolTip("局部加一层 0.8 m 深、1 m×1 m 的加密网（扁钢和原来一样），\n"
                                  "四周和底下与原网接起来 → 局部上下两层网。\n"
                                  "粗估：只把 K_m 换成 D=1 m、h=0.8 m 重算，K_i、L_M 仍用全局")
        lay.addWidget(self.chk_local)

        note = QLabel("固定：垂直接地极 85% 填充、长 3 m、φ17.3；"
                      "间距 6~10 m（按 6 m 分跨、零头摊开）")
        note.setObjectName("gNote")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)

        for w in (self.ig_spin, self.len_spin, self.wid_spin, self.rho_spin,
                  self.season_spin, self.h_spin, self.te_spin, self.years_spin,
                  self.h2_spin, self.rho2_spin, self.rnear_spin,
                  self.ion_rate_spin):
            w.valueChanged.connect(self._queue)
        self.chk_deep.stateChanged.connect(self._on_toggle)
        self.chk_physical.stateChanged.connect(self._on_toggle)
        self.chk_near.stateChanged.connect(self._on_toggle)
        self.chk_ion.stateChanged.connect(self._on_toggle)
        self.chk_surface.stateChanged.connect(self._on_toggle)
        self.thick_combo.currentIndexChanged.connect(self._on_toggle)
        self.chk_local.stateChanged.connect(self._on_toggle)
        self.gt_combo.currentIndexChanged.connect(self._on_toggle)

        scroll = QScrollArea()
        scroll.setObjectName("gParamScroll")
        scroll.setWidget(card)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setFixedWidth(448)
        return scroll

    # ------------------------------------------------------------------
    def _build_result(self) -> QWidget:
        card = QFrame()
        card.setObjectName("gCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(6)

        self.verdict = QLabel("—")
        self.verdict.setObjectName("gBanner")
        self.verdict.setWordWrap(True)
        lay.addWidget(self.verdict)

        sg = QGridLayout()
        sg.setHorizontalSpacing(26)
        sg.setVerticalSpacing(4)
        box, self.v_mat = self._stat("用的材料")
        sg.addWidget(box, 0, 0)
        box, self.v_allow = self._stat("电阻允许值")
        sg.addWidget(box, 0, 1)
        box, self.v_actual = self._stat("电阻实际值")
        sg.addWidget(box, 0, 2)
        box, self.v_ut_allow = self._stat("接触电势允许值")
        sg.addWidget(box, 0, 3)
        box, self.v_ut = self._stat("接触电势实际值")
        sg.addWidget(box, 1, 0)
        box, self.v_us_allow = self._stat("跨步电压允许值")
        sg.addWidget(box, 1, 1)
        box, self.v_us = self._stat("跨步电压实际值")
        sg.addWidget(box, 1, 2)
        box, self.v_gpr = self._stat("地电位升高")
        sg.addWidget(box, 1, 3)
        box, self.v_ut_local = self._stat("接触电势·局部加密粗估")
        sg.addWidget(box, 2, 0)
        lay.addLayout(sg)

        self.sub_allow = QLabel("")
        self.sub_allow.setObjectName("gFormula")
        self.sub_allow.setWordWrap(True)
        lay.addWidget(self.sub_allow)

        self.detail = QLabel("")
        self.detail.setObjectName("gVal")
        self.detail.setTextFormat(Qt.RichText)
        self.detail.setWordWrap(True)
        self.detail.setStyleSheet("font-weight: 400;")
        lay.addWidget(self.detail)

        self.touch_lbl = QLabel("")
        self.touch_lbl.setObjectName("gVal")
        self.touch_lbl.setTextFormat(Qt.RichText)
        self.touch_lbl.setWordWrap(True)
        self.touch_lbl.setStyleSheet("font-weight: 400;")
        lay.addWidget(self.touch_lbl)

        self.hint = QLabel("")
        self.hint.setObjectName("gBanner")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)

        lay.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("gResultScroll")
        scroll.setWidget(card)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setStyleSheet("background: transparent;")
        return scroll

    # ------------------------------------------------------------------
    def _section(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("gSection")
        return lab

    def _stat(self, title: str):
        """大号结果格：小标题 + 大数值。返回 (widget, value_label)。"""
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        t = QLabel(title)
        t.setObjectName("gField")
        val = QLabel("—")
        val.setObjectName("gStatVal")
        val.setStyleSheet("font-size: 16pt; font-weight: 700; color: #006E6B;")
        v.addWidget(t)
        v.addWidget(val)
        return box, val

    def _row(self, label: str, widget: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        lab = QLabel(label)
        lab.setObjectName("gField")
        lab.setFixedWidth(144)
        row.addWidget(lab)
        row.addWidget(widget, 1)
        return row

    def _spin(self, lo: float, hi: float, val: float, suffix: str, dec: int) -> QDoubleSpinBox:
        s = _NoWheelDoubleSpin()
        s.setRange(lo, hi)
        s.setDecimals(dec)
        s.setSingleStep(1.0 if dec == 0 else 0.1)
        s.setSuffix(suffix)
        s.setValue(val)
        return s

    # ------------------------------------------------------------------
    def _style_combo_popup(self, combo: QComboBox) -> None:
        """下拉弹出列表是独立顶层窗口，页面样式表管不到它，必须单独给 view 设样式。"""
        combo.view().setStyleSheet(
            "QAbstractItemView { background: #FFFFFF; color: #1B3A38;"
            " border: 1px solid #D3E7E5;"
            " selection-background-color: #E5F4F2; selection-color: #1B3A38;"
            " outline: none; }")

    # ------------------------------------------------------------------
    def _on_toggle(self, *_args) -> None:
        # 5000 V 放宽（4.2.1-1 第2款）只适用于有效接地
        self.chk_gpr.setEnabled(self.gt_combo.currentText() == "有效接地")
        deep = self.chk_deep.isChecked()
        self.chk_physical.setEnabled(deep)
        self.h2_spin.setEnabled(deep)
        self.rho2_spin.setEnabled(deep)
        self.rnear_spin.setEnabled(self.chk_near.isChecked())
        self.ion_rate_spin.setEnabled(self.chk_ion.isChecked())
        self.thick_combo.setEnabled(self.chk_surface.isChecked())
        self._queue()

    def _queue(self, *_args) -> None:
        self._timer.start()

    # ------------------------------------------------------------------
    def _load_ig(self, quiet: bool = False) -> None:
        try:
            import grounding_link
            data = grounding_link.load_ig()
        except Exception:
            data = None
        if not data:
            self.ig_src.setText("还没读到入地电流 → 去「入地电流计算」页点「导出到接地设计」")
            if not quiet:
                self.ig_src.setText(self.ig_src.text() + "（现在用的是手填的 I_G）")
            self._queue()
            return
        ig = float(data.get("ig_ka", 0.0))
        self.ig_spin.blockSignals(True)
        self.ig_spin.setValue(ig)
        self.ig_spin.blockSignals(False)
        gt = str(data.get("grounding_type", "有效接地") or "有效接地")
        if gt not in ("有效接地", "非有效接地"):
            gt = "有效接地"
        idx = self.gt_combo.findText(gt)
        if idx >= 0:
            self.gt_combo.blockSignals(True)
            self.gt_combo.setCurrentIndex(idx)
            self.gt_combo.blockSignals(False)
        self._on_toggle()
        self.ig_src.setText("I_G %.4f kA · %s · 导出时间 %s"
                            % (ig, gt,
                               data.get("calc_time", data.get("saved_at", "—"))))
        self._queue()

    # ------------------------------------------------------------------
    def _recompute(self) -> None:
        self._timer.stop()
        try:
            self._do_compute()
        except Exception as exc:                    # noqa: BLE001
            self.verdict.setObjectName("gBanner")
            self._repolish(self.verdict)
            self.verdict.setText("算不了：%s" % exc)
            for lab in (self.v_mat, self.v_allow, self.v_actual, self.v_ut_allow,
                        self.v_ut, self.v_us_allow, self.v_us, self.v_gpr,
                        self.v_ut_local):
                lab.setText("—")
            self.detail.setText("")
            self.touch_lbl.setText("")
            self.hint.setText("")
            self.failed.emit(str(exc))

    @staticmethod
    def _repolish(w: QWidget) -> None:
        w.style().unpolish(w)
        w.style().polish(w)

    def _set_verdict(self, ok: bool, text: str) -> None:
        self.verdict.setObjectName("gBannerOk" if ok else "gBanner")
        self._repolish(self.verdict)
        self.verdict.setText(text)

    # ------------------------------------------------------------------
    def _do_compute(self) -> None:
        ig = self.ig_spin.value()
        gt = self.gt_combo.currentText()
        L = self.len_spin.value()
        W = self.wid_spin.value()
        rho = self.rho_spin.value()
        season = self.season_spin.value()
        h = self.h_spin.value()
        te = self.te_spin.value()
        years = self.years_spin.value()

        uw = self.uw_spin.value()
        gpr_limit = ((gd.GPR_LIMIT_RAISED_V if self.chk_gpr.isChecked()
                      else gd.GPR_LIMIT_DEFAULT_V) if gt == "有效接地"
                     else gd.GPR_LIMIT_DEFAULT_V)
        # 允许值就是 2000/I_G 或 5000/I_G —— 低压反击不控制它
        allowed = gd.allowed_resistance(ig, gt, gpr_limit)
        # 低压反击只体现在「算电阻时还要继续往下降」：给“换到合格就停”的方法一个更低的目标
        if gt == "有效接地":
            target = gd.effective_gpr_cap(gpr_limit, uw) / (ig * 1000.0)
        else:
            target = allowed
        secs = gd.min_sections(ig, te)
        bar = gd.select_flat_bar(secs.grid_mm2, years)
        layout = gd.station_layout(L, W)
        grid = gd.resistance_a03(layout, rho, h, bar.width_mm, season)

        # ── 方法一：水平网 + 垂直接地极（或离子接地极替换它） ──────────────
        ion = self.chk_ion.isChecked()
        ion_plan = None
        v = None
        if ion:
            rate = self.ion_rate_spin.value() / 100.0
            ion_plan = gd.ion_replace_until_pass(
                layout, grid.rho_design, grid.R_n, target,
                gd.DEFAULT_FILL, gd.ROD_LENGTH_M, gd.ROD_DIAMETER_MM, rate)
            r1 = ion_plan.R_total
            n_rods = ion_plan.total
            ion_txt = ("离子接地极（降阻率 %.0f%%）：换 %d/%d 根 → %.6f Ω%s"
                       % (rate * 100, ion_plan.replaced, ion_plan.total,
                          ion_plan.R_total,
                          "" if ion_plan.passed else "（全换完仍不够）"))
        else:
            v = gd.vertical_electrodes(
                layout, grid.rho_design, grid.R_n,
                gd.DEFAULT_FILL, gd.ROD_LENGTH_M, gd.ROD_DIAMETER_MM)
            r1 = v.R_total
            n_rods = v.count
            ion_txt = None

        # ── 方法二：深井接地极 ──────────────────────────────────────────
        deep = None
        deep_opts = ()
        phys = False
        rho2_in = self.rho2_spin.value()
        h2_in = self.h2_spin.value()
        r2 = r1
        if self.chk_deep.isChecked():
            phys = self.chk_physical.isChecked()
            deep_opts = gd.deep_well_options(
                layout, rho, rho2_in, h2_in, r1,
                gd.DEEP_WELL_DIAMETER_M, None, phys)
            # 打够就停：从 1 口起逐口加，第一个 R ≤ 控制目标（含低压反击）就停
            deep = gd.deep_wells_until(
                layout, rho, rho2_in, h2_in, r1, target,
                gd.DEEP_WELL_DIAMETER_M, None, phys)
            r2 = deep.R_total

        # 垂直接地极落点（预览用）：边上优先、往内圈，避开打井的位置
        rod_positions = gd.vertical_electrode_positions(
            layout, gd.DEFAULT_FILL,
            deep.positions if deep is not None else ())

        # ── 方法三：与就近光伏地网相连 ─────────────────────────────────
        near = None
        r3 = r2
        if self.chk_near.isChecked():
            near = gd.nearby_grid_parallel(r2, self.rnear_spin.value())
            r3 = near.R_total

        final = r3

        # ── 地电位升高 + 低压反击（4.3.3-4-1） ─────────────────────────
        gpr_v = ig * 1000.0 * final
        withstand_v = uw
        lv = gd.low_voltage_backflash(gpr_v, withstand_v)
        lv_needed = (gt == "有效接地") and gpr_v > gd.GPR_LIMIT_DEFAULT_V
        lv_ok = (not lv_needed) or lv.passed
        r_ok = final <= allowed
        ok = r_ok and lv_ok

        # ── 接触/跨步电位差 ────────────────────────────────────────────
        ins = self.chk_surface.isChecked()
        rho_s = SURFACE_RHO_INSULATED if ins else DEFAULT_SURFACE_RHO
        h_s = float(self.thick_combo.currentData()) if ins else None
        # 深井也是垂直接地极：井数×井深 的总长并进 L_R（D.0.3-11/-12）
        L_R_deep = (deep.count * deep.depth_m) if deep is not None else 0.0
        deep_len = deep.depth_m if deep is not None else None
        ts = touch_step_calc(
            layout, ig, rho, season=season, h_m=h, d_m=bar.width_mm / 2000.0,
            L_R=n_rods * gd.ROD_LENGTH_M, rod_length_m=gd.ROD_LENGTH_M, t_s=te,
            rho_s=rho_s, cs=None, grounding_type=gt, k_ii=1.0, h_s=h_s,
            L_R_deep=L_R_deep, deep_length_m=deep_len)

        # ── 局部加密粗估（0.8 m 高、1 m 方格、上下两层连一起）─────────────
        #   粗估口径：只把 K_m 换成 D=1 m、h=0.8 m（扁钢同原来）；
        #   n / K_i / L_M 仍用全局（上下两层接成等电位，不另加 L_M）。
        local = self.chk_local.isChecked()
        local_km = None
        local_um = None
        if local:
            local_km, local_um = local_dense_touch_estimate(
                ts, bar.width_mm / 2000.0, 1.0, 0.8, 1.0)

        # 给「导出计算书」留一份快照
        self._last = dict(
            ig=ig, gt=gt, L=L, W=W, rho=rho, season=season, h=h, te=te,
            years=years, allowed=allowed, secs=secs, bar=bar, layout=layout,
            grid=grid, ion=ion,
            ion_rate=(self.ion_rate_spin.value() / 100.0) if ion else None,
            ion_plan=ion_plan, vertical=v, n_rods=n_rods, r1=r1,
            deep=deep, deep_opts=deep_opts, physical=phys,
            rho2_in=rho2_in, h2_in=h2_in,
            near=near, rnear=self.rnear_spin.value(),
            ins=ins, rho_s=rho_s, h_s=h_s, ts=ts, L_R_deep=L_R_deep,
            final=final, ok=ok, gpr_limit=gpr_limit, target=target,
            gpr_v=gpr_v, withstand_v=withstand_v, lv=lv,
            lv_needed=lv_needed, lv_ok=lv_ok, r_ok=r_ok,
            local=local, local_km=local_km, local_um=local_um,
        )

        # ── 界面 ────────────────────────────────────────────────────────
        self.v_mat.setText(bar.label)
        self.v_allow.setText("%.6f Ω" % allowed)
        self.v_actual.setText("%.6f Ω" % final)
        self.v_ut_allow.setText("%.2f V" % ts.U_t_allow)
        self.v_ut.setText("%.2f V" % ts.U_m)
        self.v_us_allow.setText("%.2f V" % ts.U_s_allow)
        self.v_us.setText("%.2f V" % ts.U_s)
        self.v_gpr.setText("%.0f V" % gpr_v)
        self.v_ut_local.setText("%.1f V" % local_um if local_um is not None else "—")
        extra = (" ｜ 计入低压反击还要继续往下降：目标 %.6f Ω" % target
                 if target < allowed - 1e-12 else "")
        self.sub_allow.setText(
            "允许 %.6f Ω（%s · %s） · 最终 ÷ 允许 = %.4f×%s"
            % (allowed, gt,
               ("%g/I_G" % gpr_limit) if gt == "有效接地" else "4 Ω",
               final / allowed, extra))
        if not r_ok:
            vtxt = ("不合格 ✗ 最终接地电阻 %.6f Ω ＞ 允许 %.6f Ω（%.3f×）"
                    % (final, allowed, final / allowed))
        elif not lv_ok:
            vtxt = ("不合格 ✗ 电阻合格，但低压反击校验不过：1.4×GPR = %.0f V ＞ 耐受 %.0f V"
                    % (lv.required_v, withstand_v))
        else:
            vtxt = "合格 ✓ 最终接地电阻 %.6f Ω ≤ 允许 %.6f Ω" % (final, allowed)
            if lv_needed:
                vtxt += "；低压反击 ✓"
        self._set_verdict(ok, vtxt)

        rows = []
        rows.append("热稳定：引下线 %d mm² ｜ 水平网 %d mm² → 选 %s"
                    "（毛 %.0f，扣腐 %.2f mm 后 %.1f）"
                    % (secs.lead_mm2, secs.grid_mm2, bar.label,
                       bar.area_mm2, bar.loss_mm, bar.net_area_mm2))
        rows.append("地网布置：站 %g×%g m，四周留边 %g / %g m（对称）→ 内净 %g×%g m ｜ "
                    "%d×%d 跨（%s ｜ %s）｜ 倒角 R=%.0f m ｜ 水平导体 %.0f m"
                    % (L, W, layout.margin_x_m, layout.margin_y_m,
                       layout.length_m, layout.width_m, layout.nx, layout.ny,
                       _span_summary(layout.spans_x), _span_summary(layout.spans_y),
                       layout.corner_radius_m, layout.total_length_m))
        rows.append("水平网 R_n = ρ·…（A.0.3）= <b>%.6f Ω</b>" % grid.R_n)
        if ion_txt:
            rows.append(ion_txt + " → 方法一 <b>%.6f Ω</b>" % r1)
        else:
            rows.append("垂直接地极 %d 根（85%%、3 m、φ17.3，η=%.2f）→ 方法一 <b>%.6f Ω</b>"
                        % (n_rods, gd.utilization_eta(n_rods), r1))
        if deep is not None:
            rows.append("深井：打够就停 %d 口 × %.0f m（%s，η=%.2f，单井 %.4f Ω；"
                        "R ≤ 目标 %.6f Ω 即停；井身 %.0f m 计入垂直接地极 L_R）→ "
                        "<b>%.6f Ω</b>%s"
                        % (deep.count, deep.depth_m,
                           "物理降阻 ρ=10" if self.chk_physical.isChecked() else "双层土",
                           deep.eta, deep.R_well, target,
                           deep.count * deep.depth_m, deep.R_total,
                           "" if deep.R_total <= target else "（全打完仍不够）"))
        if near is not None:
            rows.append("就近光伏地网 %.2f Ω（%d 根）并联 → <b>%.6f Ω</b>"
                        % (near.R_near, near.conductors, near.R_total))
        if target < allowed - 1e-12:
            rows.append("低压反击约束：GPR 须 ≤ 耐受/1.4 = %.0f V → R 还要继续降到 ≤ %.6f Ω"
                        % (uw / gd.LV_BACKFLASH_MARGIN, target))
        if gt == "有效接地":
            rows.append("地电位升高 I_G·R = <b>%.1f V</b>（限值 %g V%s）"
                        % (gpr_v, gpr_limit,
                           "，4.2.1-1 第2款放宽" if self.chk_gpr.isChecked() else ""))
        else:
            rows.append("地电位升高 I_G·R = <b>%.1f V</b>（非有效接地）" % gpr_v)
        if lv_needed:
            rows.append("低压反击（4.3.3-4-1）：0.4 kV 绕组 1 min 耐受 %.0f V vs "
                        "1.4×GPR = %.0f V → %s（%.2f×）"
                        % (withstand_v, lv.required_v,
                           "✓" if lv.passed else "✗", lv.ratio))
        elif gt == "有效接地":
            rows.append("地电位升高 ≤ 2000 V，不需按 4.3.3 校核")
        else:
            rows.append("非有效接地：不适用 4.3.3 的低压反击校核")
        if local:
            rows.append("局部加密粗估（0.8 m 高、1 m 方格、四周和底下与原网连通）："
                        "D=1 m、h=0.8 m、同扁钢 d=%.4f m → K_m=%.4f（K_i=%.4f、L_M=%.1f m "
                        "仍用全局）→ <b>U_m≈%.1f V</b>（允许 %.2f V，%.2f×）%s"
                        % (bar.width_mm / 2000.0, local_km, ts.K_i, ts.L_M,
                           local_um, ts.U_t_allow, local_um / ts.U_t_allow,
                           " ✓" if local_um <= ts.U_t_allow else " ✗"))
        self.detail.setText("<br>".join(rows))

        # 接触 / 跨步
        t_ok = ts.touch_passed and ts.step_passed
        t_html = (
            "<span style='color:#8FAFAC'>附录 D：n=%.3f · K_m=%.4f · K_s=%.4f · "
            "K_i=%.4f · K_h=%.4f · L_M=%.1f m · L_s=%.1f m · "
            "C_s=%.4f · ρ_s=%.0f%s · 接触 %.3f× %s · 跨步 %.3f× %s</span>"
        ) % (ts.n, ts.K_m, ts.K_s, ts.K_i, ts.K_h, ts.L_M, ts.L_s,
             ts.cs, ts.rho_s,
             (" ｜ h_s=%.2f m" % ts.h_s) if ts.h_s else "",
             ts.touch_ratio, "✓" if ts.touch_passed else "✗",
             ts.step_ratio, "✓" if ts.step_passed else "✗")
        self.touch_lbl.setText(t_html)

        notes = []
        if not r_ok:
            notes.append("接地电阻不够：可勾选深井接地极 / 就近光伏地网 / 离子接地极，"
                         "或加绝缘表层后看接触/跨步。")
        if not lv_ok:
            notes.append("低压反击不过（4.3.3-4-1）：0.4 kV 绕组 1 min 耐受须 ≥ 1.4×地电位升高 —— "
                         "调高耐受电压（输入）或继续降阻。")
        if lv_needed and ok:
            notes.append("GPR＞2000 V：还应满足 4.3.3 的 TN 系统、二次电缆屏蔽、"
                         "避雷器能力、隔离措施等，且接触/跨步须合格。")
        if not t_ok:
            notes.append(INSULATION_HINT)
        elif not ins:
            notes.append("接触/跨步已合格（未加绝缘表层）。")
        if local:
            notes.append("局部加密为粗估：只把 K_m 换成 D=1 m、h=0.8 m（同扁钢），"
                         "K_i、L_M 仍按全局；非规范算法，仅供参考。")
        bad = (not r_ok) or (not lv_ok) or (not t_ok)
        self.hint.setObjectName("gBanner" if bad else "gBannerOk")
        self._repolish(self.hint)
        self.hint.setText("　".join(notes) if notes else "接触/跨步已合格 ✓")

        # 预览
        self.preview.set_data(layout,
                              deep.positions if deep is not None else (),
                              has_rods=True, rods=rod_positions)
        self.computed.emit("接地设计已算：%.6f Ω" % final)


    # ------------------------------------------------------------------
    def _export_book(self) -> None:
        """把当前算例导出成 Word 计算书（放桌面）。"""
        d = getattr(self, "_last", None)
        if not d:
            QMessageBox.information(self, "导出计算书", "先算出结果再导出。")
            return
        try:
            from grounding_design_docx import build_design_book
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出计算书", "导出模块未加载：%s" % exc)
            return
        desk = Path.home() / "Desktop"
        target = desk if desk.is_dir() else Path.cwd()
        name = "接地设计计算书_%s.docx" % time.strftime("%Y%m%d_%H%M%S")
        path = target / name
        try:
            build_design_book(d, str(path))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", "%s" % exc)
            return
        self.hint.setObjectName("gBannerOk")
        self._repolish(self.hint)
        self.hint.setText("计算书已导出：%s" % path)
        QMessageBox.information(self, "导出计算书", "已保存到：\n%s" % path)

    def _export_cad(self) -> None:
        """按当前算例导出接地网平面图 DWG（放桌面）：accoreconsole 转 DWG + COM 补行距。"""
        d = getattr(self, "_last", None)
        if not d:
            QMessageBox.information(self, "导出接地图", "先算出结果再导出。")
            return
        try:
            from grounding_plan_cad import export_grounding_plan_dwg
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出接地图", "导出模块未加载：%s" % exc)
            return
        desk = Path.home() / "Desktop"
        target = desk if desk.is_dir() else Path.cwd()
        # 整个导出大约 10~20 秒（DXF → AutoCAD 转 DWG → COM 补行距）——给进度提示，别让主人以为卡了
        dlg = QProgressDialog("正在导出接地图 …", "", 0, 0, self)
        dlg.setWindowTitle("导出接地图")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setCancelButton(None)
        dlg.show()
        QApplication.processEvents()

        def _progress(msg):
            dlg.setLabelText(msg + "\n\n大约要 10~20 秒，请稍等（不要关窗口）")
            QApplication.processEvents()

        try:
            path = export_grounding_plan_dwg(d, target, progress=_progress)
        except Exception as exc:  # noqa: BLE001
            dlg.close()
            QMessageBox.warning(self, "导出失败", "%s" % exc)
            return
        dlg.close()
        self.hint.setObjectName("gBannerOk")
        self._repolish(self.hint)
        self.hint.setText("接地图已导出：%s" % path)
        QMessageBox.information(self, "导出接地图", "已保存到：\n%s" % path)