"""pet_flat.py — 单张立绘版的女仆挂件（替代 42 层分件版）。

素材：assets/pet_flat/<state>.png（同一画框、透明底、脚底对齐）
状态：neutral / sleep / pout / angry / smile / bowl
动画：整图呼吸缩放 + 左右微摆 + 上下轻浮；换表情时交叉淡化；头顶打字机气泡。

对外接口与原 WhalePetWidget 保持一致：
    ok / clicked / do(word) / say(text) / set_zoom(z) / start() / close()
"""

from __future__ import annotations

import math
import os
import random
import time
from pathlib import Path

from PyQt5.QtCore import (  # type: ignore
    QPointF, QRectF, Qt, QTimer, pyqtSignal,
)
from PyQt5.QtGui import (  # type: ignore
    QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap,
)
from PyQt5.QtWidgets import QWidget  # type: ignore

# 词 → 状态（兼容老调用方的词表）
WORD_TO_STATE = {
    "happy": "smile",
    "smile": "smile",
    "ok": "smile",
    "think": "neutral",
    "busy": "neutral",
    "neutral": "neutral",
    "idle": "neutral",
    "worried": "pout",
    "pout": "pout",
    "sad": "pout",
    "angry": "angry",
    "fail": "angry",
    "bowl": "bowl",
    "feed": "bowl",
    "sleep": "sleep",
    "yawn": "sleep",
    "wink": "smile",
    "shy": "shy",
    "sigh": "sigh",
    "sorry": "sigh",
    "hide": "hide",
    "autism": "hide",
}

BREATH_PERIOD = 4.0
BREATH_AMPLITUDE = 0.018
SWAY_PERIOD = 7.0
SWAY_PIXELS = 3.0
FLOAT_PERIOD = 5.6
FLOAT_PIXELS = 4.0

SLEEP_BREATH_PERIOD = 6.4
SLEEP_BREATH_AMPLITUDE = 0.012

FADE = 0.18          # 只换脸的表情：短淡化
CHAR_H = 1039         # 画布 724×1400 里人物主体的实际高度（缩放基准）
# 各状态内容顶端离画布顶的距离不同（扣盆那张头顶多一只盆），气泡要按各自的内容高度贴
CONTENT_H = {"hide": 1109}
CONTENT_H_DEFAULT = 1041
FADE_POSE = 0.48     # 换姿态（端碗 / 扣盆 / 睡着）用长一点的淡化，避免生硬跳帧
BUBBLE_CPS = 26
BUBBLE_MIN_S = 2.6
BUBBLE_FADE = 0.22
BUBBLE_EDGE = "#7FC9C5"
BUBBLE_INK = "#1B3A38"


class FlatPetWidget(QWidget):
    clicked = pyqtSignal()

    def __init__(self, pack_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ok = False
        self._pack = Path(pack_dir)
        self._states: dict[str, QPixmap] = {}
        self._zoom = 1.0
        self._state = "neutral"
        self._prev = None
        self._switch_t0 = 0.0
        self._fade = FADE
        self._revert_at = 0.0
        self._blink_until = 0.0
        self._next_blink = time.monotonic() + random.uniform(2.5, 5.0)
        self._bubble_text = ""
        self._bubble_t0 = 0.0
        self._bubble_dur = 0.0
        self._t0 = time.monotonic()
        self._last = self._t0
        self._breath_phase = 0.0
        self._float_phase = 0.0
        self._bboxes: dict[str, tuple[float, float, float, float]] = {}

        try:
            for name in ("neutral", "sleep", "pout", "angry", "smile", "bowl", "shy", "sigh", "hide", "blink"):
                p = self._pack / f"{name}.png"
                if not p.exists():
                    continue
                pm = QPixmap(str(p))
                if pm.isNull():
                    continue
                self._states[name] = pm
            if "neutral" in self._states:
                self.ok = True
        except Exception:  # noqa: BLE001
            self.ok = False

        # 调试：FATFISH_STATE=hide 可强制启动即某状态，方便截图核对
        forced = os.environ.get("FATFISH_STATE", "").strip()
        if forced and forced in self._states:
            self._state = forced
            self._revert_at = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(16)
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
        name = WORD_TO_STATE.get(word, "neutral")
        if name not in self._states:
            return
        now = time.monotonic()
        # 临时表情几秒后自己收回常态；neutral / sleep 常驻
        self._revert_at = 0.0 if name in ("neutral", "sleep") else now + 3.2
        if name == self._state:
            return
        self._prev = self._state
        self._switch_t0 = now
        # 姿态变化（端碗 / 扣盆 / 睡着）淡化久一点，纯换脸用短的
        pose = {"bowl", "sleep", "hide"}
        self._fade = FADE_POSE if (name in pose or self._state in pose) else FADE
        self._state = name
        self.update()

    def say(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        self._bubble_text = text
        self._bubble_t0 = time.monotonic()
        self._bubble_dur = max(BUBBLE_MIN_S, len(text) / BUBBLE_CPS + 1.8)
        self.update()

    def run_js(self, _js: str) -> None:
        self.update()

    def close(self) -> None:  # noqa: A003
        self._timer.stop()
        super().close()

    # ------------------------------------------------------------ 内部
    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.1, max(0.0, now - self._last))
        self._last = now
        asleep = self._state == "sleep"
        period = SLEEP_BREATH_PERIOD if asleep else BREATH_PERIOD
        self._breath_phase += dt * 2 * math.pi / period
        self._float_phase += dt * 2 * math.pi / FLOAT_PERIOD
        # 临时表情收回常态
        if self._revert_at and now >= self._revert_at and self._state not in ("neutral", "sleep"):
            self._revert_at = 0.0
            self._prev = self._state
            self._switch_t0 = now
            self._state = "neutral"
        # 眨眼：只在常态时触发，0.13 秒一下（用合成出来的 blink 帧）
        # 调试：设 FATFISH_BLINK_DEBUG=1 会一直保持闭眼，方便截图核对
        if os.environ.get("FATFISH_BLINK_DEBUG") == "1":
            self._blink_until = now + 1.0
        if self._state == "neutral" and now >= self._next_blink:
            self._blink_until = now + 0.13
            self._next_blink = now + random.uniform(2.5, 6.0)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self.ok:
            return
        now = time.monotonic()
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)

        pm = self._states.get(self._state)
        if pm is None:
            pm = next(iter(self._states.values()))
        # 眨眼：常态下临时用闭眼帧，不做淡化（0.13 秒，淡化反而糊）
        if self._state == "neutral" and now < self._blink_until and "blink" in self._states:
            pm = self._states["blink"]
        asleep = self._state == "sleep"
        amp = SLEEP_BREATH_AMPLITUDE if asleep else BREATH_AMPLITUDE
        breath = 1.0 + amp * math.sin(self._breath_phase)
        sway = SWAY_PIXELS * math.sin(2 * math.pi * (now - self._t0) / SWAY_PERIOD)
        bob = FLOAT_PIXELS * math.sin(self._float_phase)

        # 与老版一致：最高 480px 高，再按呼吸缩放；宽度不超过卡片
        avail_h = min(self.height() * 0.88, 540.0) * self._zoom
        k = avail_h / CHAR_H
        max_k = (self.width() - 8) / pm.width()
        k = min(k, max_k) * breath
        w, h = pm.width() * k, pm.height() * k
        x = (self.width() - w) / 2 + sway
        y = self.height() - 6 - h + bob

        # 交叉淡化
        fade = 1.0
        if self._prev is not None:
            fade = min(1.0, (now - self._switch_t0) / max(0.05, self._fade))
            prev_pm = self._states.get(self._prev)
            if prev_pm is not None and fade < 1.0:
                p.setOpacity(1.0 - fade)
                p.drawPixmap(
                    QPointF(x, y + (h - prev_pm.height() * k) / 2),
                    prev_pm.scaled(int(w), int(h), Qt.KeepAspectRatio, Qt.SmoothTransformation),
                )
                p.setOpacity(1.0)
            if fade >= 1.0:
                self._prev = None

        p.drawPixmap(QRectF(x, y, w, h).toRect(), pm)
        # 气泡贴人物头顶（不是画布顶）：扣盆那张头顶多只盆，要按它自己的内容高算
        content_h = CONTENT_H.get(self._state, CONTENT_H_DEFAULT)
        head_top = y + (pm.height() - content_h) * k
        self._draw_bubble(p, head_top)

    def _draw_bubble(self, p: QPainter, head_top: float) -> None:
        text = self._bubble_text
        if not text:
            return
        now = time.monotonic()
        age = now - self._bubble_t0
        if age > self._bubble_dur + BUBBLE_FADE:
            self._bubble_text = ""
            return
        shown = text[: max(0, int(age * BUBBLE_CPS))]
        if not shown:
            return

        font = QFont(self.font())
        font.setPointSize(max(10, font.pointSize()))
        p.setFont(font)
        fm = QFontMetrics(font)
        pad_x, pad_y, radius = 14.0, 9.0, 12.0
        max_w = self.width() - 24
        lines: list[str] = []
        cur = ""
        for ch in shown:
            if fm.horizontalAdvance(cur + ch) > max_w - pad_x * 2:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
        tw = max(fm.horizontalAdvance(s) for s in lines)
        th = fm.height() * len(lines)
        bw, bh = tw + pad_x * 2, th + pad_y * 2
        bx = (self.width() - bw) / 2
        by = head_top - bh - 16

        alpha = 255.0
        if age > self._bubble_dur:
            alpha = max(0.0, 1.0 - (age - self._bubble_dur) / BUBBLE_FADE) * 255

        p.save()
        p.setOpacity(p.opacity() * alpha / 255.0)
        path = QPainterPath()
        path.addRoundedRect(QRectF(bx, by, bw, bh), radius, radius)
        p.setPen(QPen(QColor(BUBBLE_EDGE), 1.4))
        p.setBrush(QColor(255, 255, 255, 238))
        p.drawPath(path)
        p.setPen(QColor(BUBBLE_INK))
        ty = by + pad_y + fm.ascent()
        for s in lines:
            p.drawText(QPointF(bx + pad_x, ty), s)
            ty += fm.height()
        p.restore()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
