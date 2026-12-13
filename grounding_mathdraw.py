# -*- coding: utf-8 -*-
"""接地页用的公式排版小工具：正体 + 下标 + 上标，用 QPainter 手绘。

Qt 没有数学排版，这里按 LaTeX 的观感排：基字母正体，下标缩到 0.72 号放在基线下方，
上标放在基线上方；只有英文/希腊字母按变量斜体（工程图里通常正体，保持一致用正体）。
"""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen

INK = QColor("#1B3A38")


def _font(size: float, bold: bool = False) -> QFont:
    f = QFont("Microsoft YaHei UI")
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


def _w(font: QFont, text: str) -> float:
    return QFontMetricsF(font).horizontalAdvance(text)


def draw_symbol(p: QPainter, x: float, y: float, base: str,
                sub: str = "", sup: str = "", size: float = 9.0,
                color: Optional[QColor] = None, bold: bool = False) -> float:
    """画 base+sub+sup，返回占用的宽度。y 是基线。"""
    color = color or INK
    p.setPen(QPen(color))
    f_base = _font(size, bold)
    f_small = _font(size * 0.72, bold)

    p.setFont(f_base)
    p.drawText(QPointF(x, y), base)
    cursor = x + _w(f_base, base)

    if sub:
        p.setFont(f_small)
        p.drawText(QPointF(cursor + 1.0, y + size * 0.34), sub)
        cursor += 1.0 + _w(f_small, sub)
    if sup:
        p.setFont(f_small)
        p.drawText(QPointF(cursor + 1.0, y - size * 0.42), sup)
        cursor += 1.0 + _w(f_small, sup)
    return cursor - x


def draw_text(p: QPainter, x: float, y: float, text: str,
              size: float = 9.0, color: Optional[QColor] = None,
              bold: bool = False) -> float:
    """普通文本（数字、单位、中文），返回宽度。"""
    color = color or INK
    p.setPen(QPen(color))
    f = _font(size, bold)
    p.setFont(f)
    p.drawText(QPointF(x, y), text)
    return _w(f, text)


def draw_equation(p: QPainter, x: float, y: float, parts,
                  size: float = 9.0, color: Optional[QColor] = None) -> float:
    """按顺序画一串 (base, sub, sup) 元组，返回总宽度。

    parts 里每个元素是 (base, sub, sup) 或 ("=" / "+" 等纯文本, "", "")。
    """
    color = color or INK
    cursor = x
    for base, sub, sup in parts:
        if sub or sup:
            cursor += draw_symbol(p, cursor, y, base, sub, sup, size, color)
        else:
            cursor += draw_text(p, cursor, y, base, size, color)
    return cursor - x
