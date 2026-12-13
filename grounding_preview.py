# -*- coding: utf-8 -*-
"""接地页预览图：系统简图（单线示意图）。

变压器符号按主人给的 test.dwg 重画：
- 双绕组：上圆 Y（星形）、下圆 Δ（三角形），中性点从 Y 中心引出
- 三绕组：上圆 Y（高压）、左下圆 Y（中压）、右下圆 Δ（低压）
- 自耦变：上圆 Y + 串接绕组弧线 + 右侧自耦引出，下圆 Δ
- 接地：中性点横线引出 → 竖线 → 三条递短横线；两张 Y 都接地时先并到一根竖线

固定 900×300 逻辑画布，按控件大小等比缩放居中。
"""

from __future__ import annotations

import math
from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QWidget
from grounding_mathdraw import draw_symbol, draw_text

INK = QColor("#1B3A38")
MUTED = QColor("#8FAFAC")
ACCENT = QColor("#006E6B")
FAULT = QColor("#A8563C")
GRID = QColor("#C8DEDC")
WHITE = QColor("#FFFFFF")

LW, LH = 900.0, 320.0
TR = 36.0          # 绕组圆半径（逻辑单位）


def _font(size: float = 9.0, bold: bool = False) -> QFont:
    f = QFont("Microsoft YaHei UI")
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


class SystemDiagram(QWidget):
    """系统简图。model = {levels, wiring, kind, ground_hv, ground_mv, ik1, in_, trafo, uk}"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("systemDiagram")
        self.setMinimumHeight(170)
        self._model = None

    def set_model(self, model: Optional[dict]) -> None:
        self._model = model
        self.update()

    # ------------------------------------------------------------------
    def paintEvent(self, _event) -> None:      # noqa: N802 (Qt 命名)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), WHITE)
        m = self._model
        if not m:
            p.setPen(QPen(MUTED))
            p.setFont(_font(10))
            p.drawText(self.rect(), Qt.AlignCenter, "参数齐了就在这里画系统图")
            p.end()
            return
        try:
            w = float(self.width())
            h = float(self.height())
            s = min(w / LW, h / LH, 1.4)
            p.translate((w - LW * s) / 2.0, (h - LH * s) / 2.0)
            p.scale(s, s)
            self._draw(p, m)
        finally:
            p.end()

    # ------------------------------------------------------------------
    # 绕组符号
    # ------------------------------------------------------------------
    @staticmethod
    def _wye(p: QPainter, cx: float, cy: float, r: float) -> None:
        p.setPen(QPen(INK, 1.6))
        for ang in (90.0, 210.0, 330.0):
            a = math.radians(ang)
            p.drawLine(QPointF(cx, cy),
                       QPointF(cx + r * 0.5 * math.cos(a), cy - r * 0.5 * math.sin(a)))

    @staticmethod
    def _delta(p: QPainter, cx: float, cy: float, r: float) -> None:
        p.setPen(QPen(INK, 1.6))
        d = r * 0.5
        pts = [
            QPointF(cx + d, cy),
            QPointF(cx - d * 0.5, cy + d * math.sqrt(3) / 2),
            QPointF(cx - d * 0.5, cy - d * math.sqrt(3) / 2),
        ]
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(*pts)

    @staticmethod
    def _earth(p: QPainter, x: float, y: float) -> None:
        """三条递短的横线，y 是第一条线的高度。"""
        p.setPen(QPen(INK, 1.6))
        for i, half in enumerate((16.0, 10.0, 5.0)):
            yy = y + i * 8.0
            p.drawLine(QPointF(x - half, yy), QPointF(x + half, yy))

    # ------------------------------------------------------------------
    def _draw(self, p: QPainter, m: dict) -> None:
        levels = [float(v) for v in (m.get("levels") or (110.0, 35.0))]
        kind = m.get("kind") or ("triple" if len(levels) >= 3 else "double")
        ground_hv = bool(m.get("ground_hv"))
        ground_mv = bool(m.get("ground_mv"))
        has_neutral = m.get("wiring") != "Yd11"

        pen_ink = QPen(INK, 1.6)
        pen_bus = QPen(INK, 3.2)
        pen_fault = QPen(FAULT, 2.0)

        y_hv = 40.0
        cx = 380.0
        y_top = 130.0

        # 系统电源
        src = QPointF(55.0, y_hv)
        p.setPen(pen_ink)
        p.setBrush(WHITE)
        p.drawEllipse(src, 12.0, 12.0)
        p.setFont(_font(8.5))
        p.setPen(QPen(INK))
        p.drawText(QPointF(src.x() - 13, src.y() + 28), "系统")

        # 高压母线
        p.setPen(pen_bus)
        p.drawLine(QPointF(110.0, y_hv), QPointF(650.0, y_hv))
        p.drawLine(QPointF(src.x() + 12, y_hv), QPointF(110.0, y_hv))
        p.setPen(QPen(ACCENT))
        p.setFont(_font(10, True))
        p.drawText(QPointF(110.0, y_hv - 10), "%g kV 母线" % levels[0])

        # 故障点
        x_f = 250.0
        p.setPen(pen_fault)
        p.setBrush(FAULT)
        p.drawEllipse(QPointF(x_f, y_hv), 3.0, 3.0)
        tip = QPointF(x_f, y_hv + 28)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(x_f, y_hv + 2), tip)
        arrow = QPainterPath()
        arrow.moveTo(tip.x(), tip.y())
        arrow.lineTo(tip.x() - 4.5, tip.y() - 7)
        arrow.lineTo(tip.x() + 4.5, tip.y() - 7)
        arrow.closeSubpath()
        p.fillPath(arrow, FAULT)
        p.setFont(_font(9, True))
        p.drawText(QPointF(x_f + 7, y_hv + 24), "k1")
        if m.get("ik1") is not None:
            xx = x_f + 7.0
            xx += draw_symbol(p, xx, y_hv + 40, "I", "k1", "", 9.0)
            draw_text(p, xx, y_hv + 40, " = %.2f kA" % m["ik1"], 9.0)

        # 主变符号
        p.setPen(pen_ink)
        p.setBrush(WHITE)
        top = QPointF(cx, y_top)
        p.drawEllipse(top, TR, TR)
        self._wye(p, cx, y_top, TR)

        x_neu = cx - 2.4 * TR
        y_earth = 205.0

        if kind == "triple":
            # 高压引线：母线 → 圆顶
            p.setPen(pen_ink)
            p.drawLine(QPointF(cx, y_hv), QPointF(cx, y_top - TR))
            bl = QPointF(cx - TR, y_top + 1.3 * TR)
            br = QPointF(cx + TR, y_top + 1.3 * TR)
            p.setPen(pen_ink)
            p.setBrush(WHITE)
            p.drawEllipse(bl, TR, TR)
            p.drawEllipse(br, TR, TR)
            self._wye(p, bl.x(), bl.y(), TR)
            self._delta(p, br.x(), br.y(), TR)
            # 中压 / 低压母线
            y_bus = 252.0
            p.setPen(pen_bus)
            p.drawLine(QPointF(120.0, y_bus), QPointF(cx - TR, y_bus))
            p.drawLine(QPointF(cx + TR, y_bus), QPointF(760.0, y_bus))
            p.drawLine(QPointF(bl.x(), bl.y() + TR), QPointF(bl.x(), y_bus))
            p.drawLine(QPointF(br.x(), br.y() + TR), QPointF(br.x(), y_bus))
            p.setPen(QPen(ACCENT))
            p.setFont(_font(10, True))
            p.drawText(QPointF(120.0, y_bus - 9), "%g kV 母线" % levels[1])
            p.drawText(QPointF(cx + TR, y_bus - 9), "%g kV 母线" % levels[-1])
            # 中性点
            if has_neutral:
                if ground_hv:
                    p.setPen(pen_ink)
                    p.drawLine(QPointF(cx, y_top), QPointF(x_neu, y_top))
                if ground_mv:
                    p.setPen(pen_ink)
                    p.drawLine(QPointF(bl.x() - TR, bl.y()), QPointF(x_neu, bl.y()))
                if ground_hv or ground_mv:
                    ys = [y for y in (y_top if ground_hv else None,
                                      bl.y() if ground_mv else None) if y is not None]
                    p.setPen(pen_ink)
                    p.drawLine(QPointF(x_neu, min(ys)), QPointF(x_neu, y_earth))
                    self._earth(p, x_neu, y_earth)
        elif kind == "auto":
            bot = QPointF(cx, y_top + 1.5 * TR)
            p.setPen(pen_ink)
            p.setBrush(WHITE)
            p.drawEllipse(bot, TR, TR)
            self._delta(p, bot.x(), bot.y(), TR)
            # 串接绕组弧线（自耦）：终点落在圆顶上方，作为高压引出点
            arc_end = QPointF(cx, y_top - 1.414 * TR)
            p.setPen(QPen(INK, 1.6))
            path = QPainterPath()
            acx, acy, ar = cx - 20.0, y_top, TR * 1.5
            first = True
            for deg in range(0, 71, 5):
                a = math.radians(deg)
                pt = QPointF(acx + ar * math.cos(a), acy - ar * math.sin(a))
                if first:
                    path.moveTo(pt)
                    first = False
                else:
                    path.lineTo(pt)
            p.drawPath(path)
            # 高压引线只到弧线终点，不再直通圆顶
            p.setPen(pen_ink)
            p.drawLine(QPointF(cx, y_hv), arc_end)
            # 中压引出（右侧）+ 中压母线
            y_mv = y_top
            p.setPen(pen_bus)
            p.drawLine(QPointF(cx + TR, y_mv), QPointF(760.0, y_mv))
            p.drawLine(QPointF(cx + TR, y_mv), QPointF(cx + TR, y_mv))
            p.setPen(QPen(ACCENT))
            p.setFont(_font(10, True))
            p.drawText(QPointF(440.0, y_mv + 16), "%g kV 母线" % levels[1])
            # 低压母线
            y_lv = 252.0
            p.setPen(pen_bus)
            p.drawLine(QPointF(150.0, y_lv), QPointF(780.0, y_lv))
            p.drawLine(QPointF(cx, bot.y() + TR), QPointF(cx, y_lv))
            p.setPen(QPen(ACCENT))
            p.setFont(_font(10, True))
            p.drawText(QPointF(150.0, y_lv - 9), "%g kV 母线" % levels[-1])
            # 中性点（高压）
            if has_neutral and ground_hv:
                p.setPen(pen_ink)
                p.drawLine(QPointF(cx, y_top), QPointF(x_neu, y_top))
                p.drawLine(QPointF(x_neu, y_top), QPointF(x_neu, y_earth))
                self._earth(p, x_neu, y_earth)
        else:  # double
            bot = QPointF(cx, y_top + 1.5 * TR)
            # 高压引线：母线 → 圆顶
            p.setPen(pen_ink)
            p.drawLine(QPointF(cx, y_hv), QPointF(cx, y_top - TR))
            p.setBrush(WHITE)
            p.drawEllipse(bot, TR, TR)
            self._delta(p, bot.x(), bot.y(), TR)
            # 低压母线
            y_lv = 252.0
            p.setPen(pen_bus)
            p.drawLine(QPointF(150.0, y_lv), QPointF(780.0, y_lv))
            p.drawLine(QPointF(cx, bot.y() + TR), QPointF(cx, y_lv))
            p.setPen(QPen(ACCENT))
            p.setFont(_font(10, True))
            p.drawText(QPointF(150.0, y_lv - 9), "%g kV 母线" % levels[-1])
            # 中性点
            if has_neutral:
                p.setPen(pen_ink)
                p.drawLine(QPointF(cx, y_top), QPointF(x_neu, y_top))
                if ground_hv:
                    p.drawLine(QPointF(x_neu, y_top), QPointF(x_neu, y_earth))
                    self._earth(p, x_neu, y_earth)
                else:
                    # 中性点引出但不接地
                    p.setFont(_font(8))
                    p.setPen(QPen(MUTED))
                    p.drawText(QPointF(x_neu - 38, y_top + 16), "不接地")

        # 主变标注
        p.setPen(QPen(INK))
        p.setFont(_font(9))
        p.drawText(QPointF(cx + TR + 16, y_hv + 22), m.get("wiring") or "")
        if m.get("trafo"):
            p.drawText(QPointF(cx + TR + 16, y_hv + 38), m["trafo"])
        if m.get("uk"):
            p.drawText(QPointF(cx + TR + 16, y_hv + 54), "Uk = %g %%" % m["uk"])

        # I_n 标注
        if m.get("in_") is not None:
            p.setPen(QPen(ACCENT))
            p.setFont(_font(9, True))
            xx = x_neu - 78.0
            xx += draw_symbol(p, xx, 170.0, "I", "n", "", 9.0, ACCENT, True)
            draw_text(p, xx, 170.0, " = %.2f kA" % m["in_"], 9.0, ACCENT, True)

        # 接地网
        rect = QRectF(60.0, 275.0, 740.0, 30.0)
        p.setPen(QPen(GRID, 1.0, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRect(rect)
        p.setPen(QPen(GRID, 0.8))
        x = rect.left() + 74
        while x < rect.right() - 2:
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            x += 74
        y = rect.top() + 10
        while y < rect.bottom() - 2:
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            y += 10
        p.setPen(QPen(MUTED))
        p.setFont(_font(8.5))
        p.drawText(QPointF(rect.right() - 42, rect.bottom() - 4), "接地网")












