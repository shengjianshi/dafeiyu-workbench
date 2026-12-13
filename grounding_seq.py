# -*- coding: utf-8 -*-
"""接地页预览图：正序 / 零序等效图。

零序等效图：故障点节点，左支路 X_0（系统零序）到地、
右支路 X_T（主变零序）到地，节点下方零序电流源 I_K⁽⁰⁾ 注入；
分流到主变支路的电流 ×3 就是 I_n。
"""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QWidget
from grounding_mathdraw import draw_symbol, draw_text

INK = QColor("#1B3A38")
MUTED = QColor("#8FAFAC")
ACCENT = QColor("#006E6B")
FAULT = QColor("#A8563C")
WHITE = QColor("#FFFFFF")

LW2, LH2 = 900.0, 280.0


def _font(size: float = 9.0, bold: bool = False) -> QFont:
    f = QFont("Microsoft YaHei UI")
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


def _earth(p: QPainter, x: float, y: float) -> None:
    """三条递减横线（y 是第一条的高度）。"""
    p.setPen(QPen(INK, 1.6))
    for i, half in enumerate((16.0, 10.0, 5.0)):
        yy = y + i * 8.0
        p.drawLine(QPointF(x - half, yy), QPointF(x + half, yy))


class SequenceDiagram(QWidget):
    """正序 / 零序等效图。kind = 'positive' | 'zero'。"""

    def __init__(self, kind: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("seqDiagram")
        self.setMinimumHeight(170)
        self._kind = kind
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
            p.drawText(self.rect(), Qt.AlignCenter, "算完就在这里画等效图")
            p.end()
            return
        try:
            w = float(self.width())
            h = float(self.height())
            s = min(w / LW2, h / LH2, 1.4)
            p.translate((w - LW2 * s) / 2.0, (h - LH2 * s) / 2.0)
            p.scale(s, s)
            if self._kind == "positive":
                self._positive(p, m)
            else:
                self._zero(p, m)
        finally:
            p.end()

    # ------------------------------------------------------------------
    @staticmethod
    def _block(p: QPainter, x: float, y: float, w: float, h: float, label: str) -> None:
        rect = QRectF(x, y - h / 2.0, w, h)
        p.setPen(QPen(INK, 1.6))
        p.setBrush(WHITE)
        p.drawRect(rect)
        p.setFont(_font(8.5))
        p.setPen(QPen(INK))
        p.drawText(rect, Qt.AlignCenter, label)

    @staticmethod
    def _reactor(p: QPainter, x0: float, y: float, w: float, coils: int = 3) -> None:
        """电抗符号：连续半圆（波浪），避免方框被当成电阻。"""
        seg = w / float(coils)
        path = QPainterPath(QPointF(x0, y))
        for i in range(coils):
            cx = x0 + seg * (i + 0.5)
            path.arcTo(QRectF(cx - seg / 2.0, y - seg / 2.0, seg, seg), 180, -180)
        p.setPen(QPen(INK, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    # ------------------------------------------------------------------
    def _positive(self, p: QPainter, m: dict) -> None:
        """正序等效图。三绕组模型（含 X_H/X_M 与两个故障点）走 _positive_three。"""
        if m.get("x1h") is not None:
            self._positive_three(p, m)
            return
        y = 130.0
        src = QPointF(110.0, y)
        r = 24.0
        p.setPen(QPen(INK, 1.6))
        p.setBrush(WHITE)
        p.drawEllipse(src, r, r)
        p.setFont(_font(10, True))
        p.drawText(QPointF(src.x() - 7, y + 7), "E")
        p.setFont(_font(8.5))
        p.setPen(QPen(MUTED))
        if m.get("u_ph"):
            xx = src.x() - 44.0
            xx += draw_text(p, xx, y + r + 20, "E = ", 8.5, MUTED)
            xx += draw_symbol(p, xx, y + r + 20, "U", "ph", "", 8.5, MUTED)
            draw_text(p, xx, y + r + 20, " = %.2f kV" % m["u_ph"], 8.5, MUTED)

        p.setPen(QPen(INK, 1.6))
        p.drawLine(QPointF(src.x() + r, y), QPointF(240.0, y))
        self._reactor(p, 240.0, y, 120.0)
        p.setPen(QPen(ACCENT))
        p.setFont(_font(9, True))
        if m.get("x1_pu") is not None:
            xx = draw_symbol(p, 240.0, y - 40.0, "X", "s1", "*", 9.0, ACCENT, True)
            draw_text(p, 240.0 + xx, y - 40.0, " = %.5f" % m["x1_pu"], 9.0, ACCENT, True)

        p.setPen(QPen(INK, 1.6))
        p.drawLine(QPointF(360.0, y), QPointF(520.0, y))

        # 故障点（金属性短路）
        p.setPen(QPen(FAULT, 2.0))
        p.setBrush(FAULT)
        p.drawEllipse(QPointF(520.0, y), 3.0, 3.0)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(520.0, y + 3.0), QPointF(520.0, y + 60.0))
        p.setFont(_font(9, True))
        p.drawText(QPointF(528.0, y + 22.0), "k1")
        if m.get("ik3_pu") is not None:
            xx = draw_symbol(p, 528.0, y + 38.0, "I", "k3", "*", 9.0)
            draw_text(p, 528.0 + xx, y + 38.0, " = %.2f" % m["ik3_pu"], 9.0)
        _earth(p, 520.0, y + 60.0)

        p.setPen(QPen(MUTED))
        p.setFont(_font(8.5))
        p.drawText(QPointF(240.0, 250.0),
                   "正序：只取系统侧，主变不进正序（低压侧不参与）")

    # ------------------------------------------------------------------
    def _positive_three(self, p: QPainter, m: dict) -> None:
        """三绕组正序等效：E—X1H—H母线—X_H—星点—X_M—M母线—X1M（有源再接 E）。"""
        y = 120.0
        src_x, r = 60.0, 18.0

        def node(x: float, color=None) -> None:
            p.setPen(QPen(color or INK, 1.6))
            p.setBrush(color or INK)
            p.drawEllipse(QPointF(x, y), 2.6, 2.6)
            p.setBrush(Qt.NoBrush)

        def reactor(x0: float, w: float, label: str, value) -> None:
            p.setPen(QPen(INK, 1.6))
            p.setBrush(Qt.NoBrush)
            seg = w / 3.0
            path = QPainterPath(QPointF(x0, y))
            for i in range(3):
                cx = x0 + seg * (i + 0.5)
                path.arcTo(QRectF(cx - seg / 2.0, y - seg / 2.0, seg, seg), 180, -180)
            p.drawPath(path)
            xx = draw_symbol(p, x0, y - 34.0, label[0], label[1:], "*", 9.0, ACCENT, True)
            if value is None:
                draw_text(p, x0 + xx, y - 34.0, " = ∞", 9.0, ACCENT, True)
            else:
                draw_text(p, x0 + xx, y - 34.0, " = %.5f" % value, 9.0, ACCENT, True)

        def fault(x: float, side: str, ik3: float) -> None:
            p.setPen(QPen(FAULT, 2.0))
            p.setBrush(FAULT)
            p.drawEllipse(QPointF(x, y), 3.0, 3.0)
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(x, y + 3.0), QPointF(x, y + 52.0))
            p.setFont(_font(9, True))
            p.drawText(QPointF(x + 6, y + 16), "k")
            _earth(p, x, y + 52.0)
            xx = draw_symbol(p, x + 6, y + 34.0, "I", "k3," + side, "", 8.5, FAULT)
            draw_text(p, x + 6 + xx, y + 34.0, " = %.2f kA" % ik3, 8.5, FAULT)

        # 高压侧电源 + X1H
        p.setPen(QPen(INK, 1.6))
        p.setBrush(WHITE)
        p.drawEllipse(QPointF(src_x, y), r, r)
        p.setFont(_font(10, True))
        p.drawText(QPointF(src_x - 6, y + 6), "E")
        p.drawLine(QPointF(src_x + r, y), QPointF(110.0, y))
        reactor(110.0, 80.0, "X1H", m.get("x1h"))
        node(190.0)
        fault(230.0, "H", m.get("ik3h", 0.0))

        # H 母线 → X_H → 星点
        p.setPen(QPen(INK, 1.6))
        p.drawLine(QPointF(190.0, y), QPointF(250.0, y))
        reactor(250.0, 80.0, "X_H", m.get("x_h"))
        node(330.0)

        # 星点 → X_M → M 母线
        p.drawLine(QPointF(330.0, y), QPointF(370.0, y))
        reactor(370.0, 80.0, "X_M", m.get("x_m"))
        node(450.0)
        fault(490.0, "M", m.get("ik3m", 0.0))

        # M 母线 → X1M → 有源/断开
        p.setPen(QPen(INK, 1.6))
        p.drawLine(QPointF(450.0, y), QPointF(530.0, y))
        if m.get("source", True):
            reactor(530.0, 80.0, "X1M", m.get("x1m"))
            p.drawLine(QPointF(610.0, y), QPointF(650.0, y))
            p.setBrush(WHITE)
            p.drawEllipse(QPointF(668.0, y), 18.0, 18.0)
            p.setFont(_font(10, True))
            p.drawText(QPointF(662.0, y + 6), "E")
        else:
            reactor(530.0, 80.0, "X1M", None)
            p.setPen(QPen(INK, 1.6))
            p.drawLine(QPointF(610.0, y), QPointF(632.0, y))
            p.drawLine(QPointF(640.0, y - 10.0), QPointF(640.0, y + 10.0))
            p.drawLine(QPointF(650.0, y - 10.0), QPointF(650.0, y + 10.0))
            p.setFont(_font(8.5))
            p.setPen(QPen(MUTED))
            p.drawText(QPointF(636.0, y + 32.0), "无源")

        p.setFont(_font(8.5))
        p.setPen(QPen(MUTED))
        note = ("正序：低压侧不参与；中压侧有源，右端接 E"
                if m.get("source", True)
                else "正序：低压侧不参与；中压侧无源，右端断开（X1M = ∞）")
        p.drawText(QPointF(250.0, 250.0), note)

    # ------------------------------------------------------------------
    def _zero(self, p: QPainter, m: dict) -> None:
        y = 120.0
        node = QPointF(450.0, y)
        p.setPen(QPen(FAULT))
        p.setFont(_font(8.5))
        p.drawText(QPointF(450.0, y - 14.0), "k1（故障点）")

        # 左支路：系统零序
        p.setPen(QPen(INK, 1.6))
        p.drawLine(QPointF(node.x(), y), QPointF(260.0, y))
        self._reactor(p, 140.0, y, 120.0)
        p.drawLine(QPointF(140.0, y), QPointF(80.0, y))
        p.drawLine(QPointF(80.0, y), QPointF(80.0, y + 60.0))
        _earth(p, 80.0, y + 60.0)
        p.setPen(QPen(ACCENT))
        p.setFont(_font(9, True))
        if m.get("xs0_pu") is not None:
            xx = draw_symbol(p, 140.0, y + 46.0, "X", "0", "*", 9.0, ACCENT, True)
            draw_text(p, 140.0 + xx, y + 46.0, " = %.5f" % m["xs0_pu"], 9.0, ACCENT, True)

        # 右支路：主变零序
        p.setPen(QPen(INK, 1.6))
        p.drawLine(QPointF(node.x(), y), QPointF(640.0, y))
        self._reactor(p, 640.0, y, 120.0)
        p.drawLine(QPointF(760.0, y), QPointF(820.0, y))
        p.drawLine(QPointF(820.0, y), QPointF(820.0, y + 60.0))
        _earth(p, 820.0, y + 60.0)
        p.setPen(QPen(ACCENT))
        p.setFont(_font(9, True))
        if m.get("xt0_pu") is not None:
            xx = draw_symbol(p, 640.0, y + 46.0, "X", "T", "*", 9.0, ACCENT, True)
            draw_text(p, 640.0 + xx, y + 46.0, " = %.5f" % m["xt0_pu"], 9.0, ACCENT, True)

        # 零序电流源（节点下方，注入节点）
        p.setPen(QPen(INK, 1.6))
        p.drawLine(QPointF(450.0, y), QPointF(450.0, y + 24.0))
        p.setBrush(WHITE)
        p.drawEllipse(QPointF(450.0, y + 44.0), 16.0, 16.0)
        p.drawLine(QPointF(450.0, y + 58.0), QPointF(450.0, y + 90.0))
        _earth(p, 450.0, y + 90.0)
        arrow = QPainterPath()
        arrow.moveTo(450.0, y + 32.0)
        arrow.lineTo(443.0, y + 42.0)
        arrow.lineTo(457.0, y + 42.0)
        arrow.closeSubpath()
        p.fillPath(arrow, INK)
        p.setFont(_font(8.5))
        p.setPen(QPen(INK))
        xx = 475.0
        xx += draw_symbol(p, xx, y + 52.0, "I", "K", "(0)", 8.5)
        xx += draw_text(p, xx, y + 52.0, " = ", 9.0)
        xx += draw_symbol(p, xx, y + 52.0, "I", "k1", "", 9.0)
        draw_text(p, xx, y + 52.0, "/3", 9.0)

        # I_n（主变支路电流 ×3）
        if m.get("in_ka") is not None:
            xx = 640.0
            xx += draw_symbol(p, xx, y - 44.0, "I", "n", "", 9.0, FAULT, True)
            xx += draw_text(p, xx, y - 44.0, " = 3·", 9.0, FAULT, True)
            xx += draw_symbol(p, xx, y - 44.0, "I", "T", "(0)", 9.0, FAULT, True)
            draw_text(p, xx, y - 44.0, " = %.2f kA" % m["in_ka"], 9.0, FAULT, True)

        # 底部：按标准推导写四步公式（2×2，上下标排版）
        def draw_eq(parts, x, yy, size=8.5, color=MUTED) -> float:
            for base, sub, sup, text in parts:
                if sub or sup:
                    x += draw_symbol(p, x, yy, base, sub, sup, size, color)
                else:
                    x += draw_text(p, x, yy, text or base, size, color)
            return x

        draw_eq([("X", "I", "*", ""), ("", "", "", " = "), ("I", "B", "", ""),
                 ("", "", "", "/"), ("I", "k3", "", "")], 70.0, 232.0)
        draw_eq([("X", "0", "*", ""), ("", "", "", "∥"), ("X", "T", "*", ""),
                 ("", "", "", " = 3·"), ("I", "B", "", ""), ("", "", "", "/"),
                 ("I", "k1", "", ""), ("", "", "", " − 2"), ("X", "I", "*", "")],
                470.0, 232.0)
        draw_eq([("X", "0", "*", ""), ("", "", "", " = "), ("X", "T", "*", ""),
                 ("", "", "", "·("), ("X", "0", "*", ""), ("", "", "", "∥"),
                 ("X", "T", "*", ""), ("", "", "", ")/("), ("X", "T", "*", ""),
                 ("", "", "", " − "), ("X", "0", "*", ""), ("", "", "", "∥"),
                 ("X", "T", "*", ""), ("", "", "", ")")], 70.0, 258.0)
        draw_eq([("I", "n", "", ""), ("", "", "", " = "), ("I", "k1", "", ""),
                 ("", "", "", "·"), ("X", "0", "*", ""),
                 ("", "", "", "/("), ("X", "0", "*", ""), ("", "", "", " + "),
                 ("X", "T", "*", ""), ("", "", "", ")")], 470.0, 258.0)










