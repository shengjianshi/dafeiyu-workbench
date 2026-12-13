# -*- coding: utf-8 -*-
"""接地页预览图：系统简图（单线示意图）。

固定 1000×240 的逻辑画布，按控件大小等比缩放居中——窗口再小也不会挤成一团。
只画“看得懂流程”的简图：系统—母线—主变—母线，故障点与中性点入地。
"""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QWidget

INK = QColor("#1B3A38")
MUTED = QColor("#8FAFAC")
ACCENT = QColor("#006E6B")
FAULT = QColor("#A8563C")
GRID = QColor("#C8DEDC")
WHITE = QColor("#FFFFFF")

#: 逻辑画布
LW, LH = 1000.0, 240.0


def _font(size: float = 9.0, bold: bool = False) -> QFont:
    f = QFont("Microsoft YaHei UI")
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


class SystemDiagram(QWidget):
    """系统简图。model = {levels, wiring, ik1, in_, trafo, uk}"""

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
            s = min(w / LW, h / LH, 1.35)
            p.translate((w - LW * s) / 2.0, (h - LH * s) / 2.0)
            p.scale(s, s)
            self._draw(p, m)
        finally:
            p.end()

    # ------------------------------------------------------------------
    def _draw(self, p: QPainter, m: dict) -> None:
        levels = [float(v) for v in (m.get("levels") or (110.0, 35.0))]
        if len(levels) == 1:
            levels = [levels[0], 0.0]

        pen_ink = QPen(INK, 1.6)
        pen_bus = QPen(INK, 3.2)
        pen_fault = QPen(FAULT, 2.0)

        y_hv = 40.0

        # 系统电源
        src = QPointF(55.0, y_hv)
        p.setPen(pen_ink)
        p.setBrush(WHITE)
        p.drawEllipse(src, 13.0, 13.0)
        p.setFont(_font(8.5))
        p.setPen(QPen(INK))
        p.drawText(QPointF(src.x() - 13, src.y() + 30), "系统")

        # 高压母线
        p.setPen(pen_bus)
        p.drawLine(QPointF(110.0, y_hv), QPointF(620.0, y_hv))
        p.drawLine(QPointF(src.x() + 13, y_hv), QPointF(110.0, y_hv))
        p.setPen(QPen(ACCENT))
        p.setFont(_font(10, True))
        p.drawText(QPointF(110.0, y_hv - 10), "%g kV 母线" % levels[0])

        # 故障点
        x_f = 290.0
        p.setPen(pen_fault)
        p.setBrush(FAULT)
        p.drawEllipse(QPointF(x_f, y_hv), 3.0, 3.0)
        tip = QPointF(x_f, y_hv + 30)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(x_f, y_hv + 2), tip)
        arrow = QPainterPath()
        arrow.moveTo(tip.x(), tip.y())
        arrow.lineTo(tip.x() - 4.5, tip.y() - 7)
        arrow.lineTo(tip.x() + 4.5, tip.y() - 7)
        arrow.closeSubpath()
        p.fillPath(arrow, FAULT)
        p.setFont(_font(9, True))
        p.drawText(QPointF(x_f + 7, y_hv + 26), "k1")
        ik1 = m.get("ik1")
        if ik1:
            p.setFont(_font(9))
            p.drawText(QPointF(x_f + 7, y_hv + 42), "I_k1 = %.2f kA" % ik1)

        # 主变（两圆竖排）
        cx = 420.0
        r = 17.0
        c1 = QPointF(cx, 92.0)
        c2 = QPointF(cx, c1.y() + 2 * r + 4)
        p.setPen(pen_ink)
        p.setBrush(WHITE)
        p.drawEllipse(c1, r, r)
        p.drawEllipse(c2, r, r)
        p.drawLine(QPointF(cx, y_hv), QPointF(cx, c1.y() - r))

        # 主变标注（母线下方右侧，避开故障文字）
        p.setPen(QPen(INK))
        p.setFont(_font(9))
        p.drawText(QPointF(cx + r + 12, y_hv + 26), m.get("wiring") or "")
        if m.get("trafo"):
            p.drawText(QPointF(cx + r + 12, y_hv + 42), m["trafo"])
        if m.get("uk"):
            p.drawText(QPointF(cx + r + 12, y_hv + 58), "Uk = %g %%" % m["uk"])

        # 中性点 → 接地网（走左侧，不压低压母线）
        y_grid_top = 192.0
        x_neu = 95.0
        p.setPen(pen_ink)
        p.drawLine(QPointF(cx - r, c1.y()), QPointF(x_neu, c1.y()))
        p.drawLine(QPointF(x_neu, c1.y()), QPointF(x_neu, y_grid_top - 14))
        self._ground(p, x_neu, y_grid_top - 14)
        if m.get("in_") is not None:
            p.setPen(QPen(ACCENT))
            p.setFont(_font(9, True))
            p.drawText(QPointF(x_neu + 10, 134.0), "I_n = %.2f kA" % m["in_"])

        # 低压母线
        y_lv = 162.0
        p.setPen(pen_bus)
        p.drawLine(QPointF(150.0, y_lv), QPointF(800.0, y_lv))
        p.drawLine(QPointF(cx, c2.y() + r), QPointF(cx, y_lv))
        p.setPen(QPen(ACCENT))
        p.setFont(_font(10, True))
        p.drawText(QPointF(150.0, y_lv - 10), "%g kV 母线" % levels[-1])

        # 中压母线（三级）
        if len(levels) >= 3:
            y_mv = 124.0
            p.setPen(pen_bus)
            p.drawLine(QPointF(560.0, y_mv), QPointF(940.0, y_mv))
            p.drawLine(QPointF(cx, (c1.y() + c2.y()) / 2), QPointF(560.0, y_mv))
            p.setPen(QPen(ACCENT))
            p.setFont(_font(10, True))
            p.drawText(QPointF(560.0, y_mv - 10), "%g kV 母线" % levels[1])
            p.setPen(QPen(MUTED))
            p.setFont(_font(8.5))
            p.drawText(QPointF(680.0, y_mv + 16), "（三级示意，暂按两绕组画）")

        # 接地网
        rect = QRectF(60.0, y_grid_top, 800.0, LH - 8.0 - y_grid_top)
        p.setPen(QPen(GRID, 1.0, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRect(rect)
        p.setPen(QPen(GRID, 0.8))
        step = 80.0
        x = rect.left() + step
        while x < rect.right() - 2:
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            x += step
        y = rect.top() + 13
        while y < rect.bottom() - 2:
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            y += 13
        p.setPen(QPen(MUTED))
        p.setFont(_font(8.5))
        p.drawText(QPointF(rect.right() - 42, rect.bottom() - 4), "接地网")

    # ------------------------------------------------------------------
    def _ground(self, p: QPainter, x: float, y: float) -> None:
        """接地符号：三条递短的横线。"""
        p.setPen(QPen(INK, 1.6))
        for i, half in enumerate((10.0, 6.5, 3.0)):
            yy = y + i * 4
            p.drawLine(QPointF(x - half, yy), QPointF(x + half, yy))

