# -*- coding: utf-8 -*-
"""大肥鱼桌宠：Qt 原生分层合成（参考旧骨骼包的 pivot / deformer 思路）。

分组（对应旧 model.json 里的 neck / head / tailBend / hairSway）：
    body_base  后发、躯干等底层
    tail       鲸尾，绕尾根 pivot 摆动（tailBend）
    head_back  两侧前发，绕颈点轻摆（hairSway）
    body_mid   裙、腰结、手臂
    head_front 脸、五官、头饰、鳍耳、刘海、呆毛，绕颈点晃动（head）

表情联动：
    do() 设置基态；love/surprised/dizzy/drag 会在几秒后自动回到 neutral；
    「开心」脸已退役（观感怪），happy 统一映射成 neutral；
    neutral 时每 2.5~6 秒眨一次眼（用 sleep 的眼睛 + neutral 的嘴合成）；
    sleep 时动作整体放慢。

对外 API 与旧 whale_pet.WhalePetWidget 一致。
"""
from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path

from PyQt6.QtCore import QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtWidgets import QWidget

WORD_TO_EXPR = {
    "stand": "neutral",
    "neutral": "neutral",
    "happy": "smile",     # 微笑变体：正常眼睛 + 张嘴笑，不用闭眼的 ^_^ 脸
    "sleep": "sleep",
    "thinking": "neutral",
    "worried": "drag",
    "love": "love",
    "surprised": "surprised",
    "dizzy": "dizzy",
    "drag": "drag",
}

# ---------------------------------------------------------------- 动画参数
BREATH_PERIOD = 4.0
BREATH_AMPLITUDE = 0.018
SWAY_PERIOD = 7.0
SWAY_PIXELS = 3.0
HEAD_PERIOD = 5.0
HEAD_ANGLE = 4.0
TAIL_PERIOD = 2.6
TAIL_ANGLE = 8.0

# 睡着时放慢
SLEEP_BREATH_PERIOD = 6.4
SLEEP_BREATH_AMPLITUDE = 0.012
SLEEP_HEAD_ANGLE = 1.6
SLEEP_TAIL_ANGLE = 3.0

# 表情自动回落时间（秒）
EXPR_REVERT = {"smile": 2.5, "love": 4.0, "surprised": 1.2, "dizzy": 2.0, "drag": 2.5}

# 眨眼
BLINK_MIN, BLINK_MAX = 2.5, 6.0
BLINK_DURATION = 0.13

# ---------------------------------------------------------------- 分组
BODY_BASE = {"hair_back", "hair_back_curl", "arm_far", "leg_back", "skirt_shadow", "leg_front", "torso_up"}
BODY_MID = {"arm_far_end_front", "skirt", "waist_bow_front", "arm_near"}
HEAD_BACK = {"hair_front_right", "hair_front_left"}
TAIL_SET = {"tail"}
GROUP_ORDER = ("body_base", "tail", "head_back", "body_mid", "head_front")

NECK_PIVOT = QPointF(256.0, 208.0)
TAIL_PIVOT = QPointF(312.0, 318.0)


class WhalePetWidget(QWidget):
    """分层合成的桌宠控件（名字保留，方便替换旧实现）。"""

    clicked = pyqtSignal()

    def __init__(self, pack_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ok = False
        self._pack = Path(pack_dir)
        self._layers: dict[str, dict] = {}
        self._expr_cfg: dict[str, dict] = {}
        self._groups_cache: dict[str, dict] = {}
        self._base = "neutral"
        self._expr = "neutral"
        self._until = 0.0
        self._blink_until = 0.0
        self._next_blink = 0.0
        self._zoom = 1.0
        self._t0 = time.monotonic()
        self._bounds = (135, 21, 453, 500)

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
        # blink / smile 是运行时合成表情，不在 layer_order.json 的表情表里
        if name not in self._expr_cfg and name not in ("blink", "smile"):
            return
        now = time.monotonic()
        self._base = name
        if name in ("neutral", "sleep"):
            self._until = 0.0
        else:
            self._until = now + EXPR_REVERT.get(name, 3.0)
        if name != "neutral":
            self._blink_until = 0.0
        self.update()

    def say(self, text: str) -> None:
        return

    def run_js(self, js: str) -> None:
        if "reload" in js:
            self._groups_cache.clear()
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

    @staticmethod
    def _group_of(lid: str) -> str:
        if lid in TAIL_SET:
            return "tail"
        if lid in HEAD_BACK:
            return "head_back"
        if lid in BODY_MID:
            return "body_mid"
        if lid in BODY_BASE:
            return "body_base"
        return "head_front"

    def _draw_order(self, name: str) -> list[str]:
        """名字 → 图层顺序。blink / smile 是合成表情。"""
        if name in ("blink", "smile"):
            order = list(self._expr_cfg.get("neutral", {}).get("draw_order", []))
            if name == "smile":
                # 正常眼睛 + 张嘴笑：只换嘴，不换眼
                return [("happy_mouth" if lid == "neutral_mouth" else lid) for lid in order]
            eyes = [lid for lid in order if lid.startswith(("eyeL_", "eyeR_"))]
            if not eyes:
                return order
            idx = order.index(eyes[0])
            rest = [lid for lid in order if lid not in eyes]
            rest.insert(idx, "sleep_eyeL")
            rest.insert(idx + 1, "sleep_eyeR")
            return rest
        entry = self._expr_cfg.get(name) or self._expr_cfg.get("neutral", {})
        return entry.get("draw_order", [])

    def _groups(self, name: str) -> dict[str, tuple[QPixmap, float, float]]:
        cached = self._groups_cache.get(name)
        if cached is not None:
            return cached
        order = self._draw_order(name)
        buckets: dict[str, list[str]] = {g: [] for g in GROUP_ORDER}
        for lid in order:
            buckets[self._group_of(lid)].append(lid)

        groups: dict[str, tuple[QPixmap, float, float]] = {}
        for g in GROUP_ORDER:
            ids = [i for i in buckets[g] if i in self._layers]
            if not ids:
                continue
            x0 = min(self._layers[i]["bounds"][0] for i in ids)
            y0 = min(self._layers[i]["bounds"][1] for i in ids)
            x1 = max(self._layers[i]["bounds"][2] for i in ids)
            y1 = max(self._layers[i]["bounds"][3] for i in ids)
            pm = QPixmap(int(x1 - x0 + 1), int(y1 - y0 + 1))
            pm.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pm)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            for lid in ids:
                layer = QPixmap(str(self._pack / self._layers[lid]["file"]))
                if layer.isNull():
                    continue
                painter.drawPixmap(int(-x0), int(-y0), layer)
            painter.end()
            groups[g] = (pm, x0, y0)

        if len(self._groups_cache) >= 4:
            self._groups_cache.pop(next(iter(self._groups_cache)))
        self._groups_cache[name] = groups
        return groups

    def _tick(self) -> None:
        now = time.monotonic()
        if self._until and now >= self._until:
            self._base = "neutral"
            self._until = 0.0
        expr = self._base
        if expr == "neutral":
            if not self._next_blink:
                self._next_blink = now + random.uniform(BLINK_MIN, BLINK_MAX)
            if now >= self._next_blink:
                self._blink_until = now + BLINK_DURATION
                self._next_blink = now + random.uniform(BLINK_MIN, BLINK_MAX)
            if now < self._blink_until:
                expr = "blink"
        self._expr = expr
        self.update()

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, event) -> None:  # noqa: N802
        if not self.ok:
            return
        p = QPainter(self)
        p.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )

        x0, y0, x1, y1 = self._bounds
        cx = (x0 + x1) / 2
        by = y1 + 1
        char_h = max(1, by - y0)

        sleepy = self._base == "sleep"
        t = time.monotonic() - self._t0
        breath_p = SLEEP_BREATH_PERIOD if sleepy else BREATH_PERIOD
        breath_a = SLEEP_BREATH_AMPLITUDE if sleepy else BREATH_AMPLITUDE
        head_a_max = SLEEP_HEAD_ANGLE if sleepy else HEAD_ANGLE
        tail_a_max = SLEEP_TAIL_ANGLE if sleepy else TAIL_ANGLE

        breath = 1.0 + breath_a * math.sin(2 * math.pi * t / breath_p)
        sway = SWAY_PIXELS * math.sin(2 * math.pi * t / SWAY_PERIOD)
        head_a = head_a_max * math.sin(2 * math.pi * t / HEAD_PERIOD)
        tail_a = tail_a_max * math.sin(2 * math.pi * t / TAIL_PERIOD + 0.8)

        base_h = min(self.height() * 0.86, 480.0) * self._zoom
        s = base_h / char_h
        max_w = max(1.0, self.width() - 6) / max(1, x1 - x0 + 1)
        s = min(s, max_w) * breath

        p.translate(self.width() / 2 + sway, self.height() - 8)
        p.scale(s, s)
        p.translate(-cx, -by)

        groups = self._groups(self._expr)
        for g in GROUP_ORDER:
            item = groups.get(g)
            if item is None:
                continue
            pm, gx, gy = item
            if g == "head_back":
                p.save()
                p.translate(NECK_PIVOT)
                p.rotate(head_a * 0.55)
                p.translate(-NECK_PIVOT)
                p.drawPixmap(QPointF(gx, gy), pm)
                p.restore()
            elif g == "head_front":
                p.save()
                p.translate(NECK_PIVOT)
                p.rotate(head_a)
                p.translate(-NECK_PIVOT)
                p.drawPixmap(QPointF(gx, gy), pm)
                p.restore()
            elif g == "tail":
                p.save()
                p.translate(TAIL_PIVOT)
                p.rotate(tail_a)
                p.translate(-TAIL_PIVOT)
                p.drawPixmap(QPointF(gx, gy), pm)
                p.restore()
            else:
                p.drawPixmap(QPointF(gx, gy), pm)
        p.end()

    # ------------------------------------------------------------ 交互
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
