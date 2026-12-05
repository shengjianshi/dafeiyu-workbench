# -*- coding: utf-8 -*-
"""大肥鱼桌宠：Qt 原生分层合成（替代 WebEngine 版）。

读取 assets/pet_parts/ 的分件（透明 PNG + layer_order.json），
按表情合成成一张整图，再叠「呼吸 + 轻微左右摆」的程序动画。

对外 API 与旧 whale_pet.WhalePetWidget 保持一致：
    ok / clicked / set_zoom() / do() / say() / start() / close() / run_js()
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtWidgets import QWidget

# 旧接口的“动作词” → 新表情名
WORD_TO_EXPR = {
    "stand": "neutral",
    "neutral": "neutral",
    "happy": "happy",
    "sleep": "sleep",
    "thinking": "neutral",
    "worried": "drag",
    "love": "love",
    "surprised": "surprised",
    "dizzy": "dizzy",
    "drag": "drag",
}

BREATH_PERIOD = 4.0     # 呼吸周期（秒）
BREATH_AMPLITUDE = 0.018
SWAY_PERIOD = 7.0       # 左右摆周期（秒）
SWAY_PIXELS = 3.0


class WhalePetWidget(QWidget):
    """分层合成的桌宠控件。名字保留，方便直接替换旧实现。"""

    clicked = pyqtSignal()

    def __init__(self, pack_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ok = False
        self._pack = Path(pack_dir)
        self._layers: dict[str, dict] = {}
        self._expr_cfg: dict[str, dict] = {}
        self._pix_cache: dict[str, QPixmap] = {}
        self._expr = "neutral"
        self._zoom = 1.0
        self._t0 = time.monotonic()
        self._bounds = (135, 21, 453, 500)  # 失败时的兜底

        try:
            cfg = json.loads((self._pack / "layer_order.json").read_text(encoding="utf-8"))
            self._layers = cfg["layers"]
            self._expr_cfg = cfg["expressions"]
            self._compute_bounds()
            self.ok = True
        except Exception:  # noqa: BLE001
            self.ok = False

        self._timer = QTimer(self)
        self._timer.setInterval(16)   # 60fps
        self._timer.timeout.connect(self._tick)
        if self.ok:
            self._timer.start()

    # ------------------------------------------------------------ 对外接口
    def start(self) -> None:
        if self.ok and not self._timer.isActive():
            self._timer.start()

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.2, float(zoom))
        self.update()

    def do(self, word: str) -> None:
        name = WORD_TO_EXPR.get(word, "neutral")
        if name in self._expr_cfg:
            self._expr = name
            self.update()

    def say(self, text: str) -> None:
        # 气泡由主窗口负责；这里只保留接口
        return

    def run_js(self, js: str) -> None:
        if "reload" in js:
            self._pix_cache.clear()
            self.update()

    def close(self) -> None:  # noqa: A003
        self._timer.stop()
        super().close()

    # ------------------------------------------------------------ 内部
    def _compute_bounds(self) -> None:
        xs0 = ys0 = 10 ** 9
        xs1 = ys1 = -1
        for lid in self._expr_cfg.get("neutral", {}).get("draw_order", []):
            b = self._layers.get(lid, {}).get("bounds")
            if not b:
                continue
            xs0, ys0 = min(xs0, b[0]), min(ys0, b[1])
            xs1, ys1 = max(xs1, b[2]), max(ys1, b[3])
        if xs1 > xs0:
            self._bounds = (xs0, ys0, xs1, ys1)

    def _pixmap(self, name: str) -> QPixmap:
        if name in self._pix_cache:
            return self._pix_cache[name]
        pm = QPixmap(1024, 1024)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        entry = self._expr_cfg.get(name) or self._expr_cfg.get("neutral", {})
        for lid in entry.get("draw_order", []):
            info = self._layers.get(lid)
            if not info:
                continue
            layer = QPixmap(str(self._pack / info["file"]))
            if layer.isNull():
                continue
            painter.drawPixmap(0, 0, layer)
        painter.end()
        self._pix_cache[name] = pm
        return pm

    def _tick(self) -> None:
        self.update()

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, event) -> None:  # noqa: N802
        if not self.ok:
            return
        p = QPainter(self)
        p.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        pm = self._pixmap(self._expr)
        x0, y0, x1, y1 = self._bounds
        cx = (x0 + x1) / 2
        by = y1 + 1
        char_h = max(1, by - y0)

        t = time.monotonic() - self._t0
        breath = 1.0 + BREATH_AMPLITUDE * math.sin(2 * math.pi * t / BREATH_PERIOD)
        sway = SWAY_PIXELS * math.sin(2 * math.pi * t / SWAY_PERIOD)

        base_h = min(self.height() * 0.86, 480.0) * self._zoom
        s = base_h / char_h
        # 窄卡片时按宽度收，别把尾巴/手臂切掉
        max_w = max(1.0, self.width() - 6) / max(1, x1 - x0 + 1)
        s = min(s, max_w) * breath

        p.translate(self.width() / 2 + sway, self.height() - 8)
        p.scale(s, s)
        p.translate(-cx, -by)
        p.drawPixmap(0, 0, pm)
        p.end()

    # ------------------------------------------------------------ 交互
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
