# -*- coding: utf-8 -*-
"""大肥鱼桌宠：Qt 原生分层合成（参考旧骨骼包的 pivot / deformer 思路）。

分组（对应旧 model.json 里的 neck / head / tailBend / hairSway）：
    body_base  后发、躯干等底层
    tail       鲸尾，绕尾根 pivot 摆动（tailBend）
    head_back  两侧前发，绕颈点轻摆（hairSway）
    body_mid   裙、腰结、手臂
    head_front 脸、五官、头饰、鳍耳、刘海、呆毛，绕颈点晃动（head）
    嘴巴单独一层，换表情时做淡入淡出

表情切换：先闭眼 130ms（切换在闭眼时完成），嘴巴 220ms 交叉淡入淡出。
对外 API 与旧 whale_pet.WhalePetWidget 一致。
"""
from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

WORD_TO_EXPR = {
    "stand": "neutral",
    "neutral": "neutral",
    "happy": "smile",     # 微笑变体：正常眼睛 + 浅笑嘴
    "sleep": "sleep",
    "thinking": "think",
    "worried": "think",   # 新分件暂无「无奈」表情，先用思考脸
    "love": "love",
    "surprised": "surprised",
    "dizzy": "dizzy",
    "drag": "drag",
    "wink": "wink",
    "shy": "shy",
    "yawn": "yawn",
    "think": "think",
}

# 用现有图层合成的表情：不用额外美术资源
#   left_closed / both_closed  换闭眼层
#   mouth                      指定的嘴层
#   mouth_scale                嘴放大倍数（以嘴部中心为基准）
#   look                       虹膜+高光的位移（画布像素）
#   blush                      脸颊红晕
SYNTH = {
    "wink": {"left_closed": True, "mouth": "happy_mouth"},
    "shy": {"blush": True, "overlay": "blush_shy.png"},
    "yawn": {"both_closed": True, "mouth": "yawn_mouth", "mouth_scale": 1.0},
    "think": {"look": (-3.0, -4.0)},
}
OVERLAY_TAU = 0.14   # 换脸渐入渐出的时间常数（秒）

# ---------------------------------------------------------------- 动画参数
BREATH_PERIOD = 4.0
BREATH_AMPLITUDE = 0.018
SWAY_PERIOD = 7.0
SWAY_PIXELS = 3.0
HEAD_PERIOD = 5.0
HEAD_ANGLE = 4.0
TAIL_PERIOD = 2.6
TAIL_ANGLE = 8.0

SLEEP_BREATH_PERIOD = 6.4
SLEEP_BREATH_AMPLITUDE = 0.012
SLEEP_HEAD_ANGLE = 1.6
SLEEP_TAIL_ANGLE = 3.0

EXPR_REVERT = {"smile": 2.5, "love": 4.0, "surprised": 1.2, "dizzy": 2.0, "drag": 2.5,
               "wink": 1.2, "shy": 2.6, "yawn": 1.8, "think": 4.0}

# 各表情的嘴部微调（画布像素），不影响其它表情
MOUTH_OFFSET = {"smile": (0.0, -2.0), "sleep": (0.0, 3.0)}
# 各表情的嘴部缩放（以嘴部中心为基准）
MOUTH_SCALE = {"sleep": 1.18}

BLINK_MIN, BLINK_MAX = 2.5, 6.0
BLINK_DURATION = 0.13
SWITCH_BLINK = 0.13      # 换表情时闭眼时长
# 个别表情自己就带闭眼/慢动作；wink 用更长的眨眼过渡，看起来是慢慢眯眼
SWITCH_BLINK_BY_EXPR = {"wink": 0.32, "yawn": 0.12, "sleep": 0.18}
HEAD_FADE = 0.0          # >0 时头部交叉淡化（会出叠影，默认关）
MOUTH_FADE = 0.16        # 嘴巴交叉淡入淡出时长（略长于闭眼，收尾时眼睛刚睁开）
SLEEP_EASE_TAU = 1.1     # 进入/退出睡眠的过渡时间常数（秒）

# 气泡
BUBBLE_CPS = 26          # 打字机：每秒出几个字
BUBBLE_MIN_S = 2.6       # 最短停留
BUBBLE_FADE = 0.22       # 淡出时长
BUBBLE_EDGE = "#7FC9C5"
BUBBLE_INK = "#1B3A38"

# ---------------------------------------------------------------- 分组
BODY_BASE = {"hair_back", "hair_back_curl", "arm_far", "leg_back", "skirt_shadow", "leg_front", "torso_up"}
BODY_MID = {"arm_far_end_front", "skirt", "waist_bow_front", "arm_near"}
HEAD_BACK = {"hair_front_right", "hair_front_left"}
TAIL_SET = {"tail"}
MOUTH_IDS = {"neutral_mouth", "happy_mouth", "love_mouth", "sleep_mouth", "yawn_mouth",
             "surprised_mouth", "dizzy_mouth", "drag_mouth"}
EYE_PREFIX = ("eyeL_", "eyeR_", "sleep_eye", "happy_eye", "love_eye",
              "surprised_eye", "dizzy_eye", "drag_eye")
IRIS_IDS = {"eyeL_iris", "eyeR_iris", "eyeL_hl", "eyeR_hl"}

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
        self._layer_cache: dict[str, tuple] = {}
        self._mouth_cache: dict[str, tuple] = {}
        self._overlay_cache: dict[str, object] = {}
        self._overlay_alpha = 0.0
        self._warm_queue: list[tuple[str, bool]] = []
        self._warm_next = 0.0
        self._base = "neutral"
        self._expr = "neutral"
        self._prev_expr: str | None = None
        self._switch_t0 = 0.0
        self._until = 0.0
        self._blink_close_until = 0.0
        self._next_blink = 0.0
        self._zoom = 1.0
        self._t0 = time.monotonic()
        self._last_adv = self._t0
        self._sleepiness = 0.0
        self._breath_phase = 0.0
        self._head_phase = 0.0
        self._tail_phase = 0.0
        self._breath = 1.0
        self._sway = 0.0
        self._head_a = 0.0
        self._tail_a = 0.0
        self._bubble_text = ""
        self._bubble_t0 = 0.0
        self._bubble_dur = 0.0
        self._bounds = (135, 21, 453, 500)

        try:
            cfg = json.loads((self._pack / "layer_order.json").read_text(encoding="utf-8"))
            self._layers = cfg["layers"]
            self._expr_cfg = cfg["expressions"]
            self._compute_bounds()
            self.ok = True
            # 分件画布可能是 1024 / 2048 / 3072：默认按 1024 基准等比缩放；
            # 若 layer_order.json 里带了 rig（支点/红晕），以 rig 的画布坐标为准
            try:
                self._cs = float(cfg.get("canvas", {}).get("width", 1024)) / 1024.0
            except Exception:  # noqa: BLE001
                self._cs = 1.0
            rig = cfg.get("rig") or {}
            neck = rig.get("neck")
            tail = rig.get("tail")
            self._neck = (QPointF(float(neck[0]), float(neck[1])) if neck
                          else QPointF(NECK_PIVOT.x() * self._cs, NECK_PIVOT.y() * self._cs))
            self._tail_pivot = (QPointF(float(tail[0]), float(tail[1])) if tail
                                else QPointF(TAIL_PIVOT.x() * self._cs, TAIL_PIVOT.y() * self._cs))
            self._blush = rig.get("blush")
            self._blush_r = rig.get("blush_radius") or [26.0 * self._cs, 16.0 * self._cs]
            self._mouth_off = {
                k: (v[0] * self._cs, v[1] * self._cs) for k, v in MOUTH_OFFSET.items()
            }
        except Exception:  # noqa: BLE001
            self.ok = False

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        if self.ok:
            self._timer.start()

    # ------------------------------------------------------------ 对外接口
    def start(self) -> None:
        if self.ok and not self._timer.isActive():
            self._timer.start()
        if self.ok and not self._warm_queue and not getattr(self, "_warm_started", False):
            self._warm_started = True
            QTimer.singleShot(350, self._begin_warm)

    def _begin_warm(self) -> None:
        """启动后空闲时预生成常用表情，避免第一次切表情卡一下。"""
        if not self.ok or self._warm_queue:
            return
        self._warm_queue = [
            ("smile", True), ("smile", False), ("neutral", True),
            ("drag", True), ("love", True), ("sleep", True),
        ]
        self._warm_next = time.monotonic()

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.2, float(zoom))
        self.update()

    def do(self, word: str) -> None:
        name = WORD_TO_EXPR.get(word, "neutral")
        # blink / smile / SYNTH 都是运行时合成表情，不在 layer_order.json 里
        if name not in self._expr_cfg and name not in ("blink", "smile") and name not in SYNTH:
            return
        now = time.monotonic()
        self._base = name
        self._until = 0.0 if name in ("neutral", "sleep") else now + EXPR_REVERT.get(name, 3.0)
        self._switch_to(name, now)
        self.update()

    def say(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        self._bubble_text = text
        self._bubble_t0 = time.monotonic()
        self._bubble_dur = max(BUBBLE_MIN_S, len(text) / BUBBLE_CPS + 1.8)
        self.update()

    def run_js(self, js: str) -> None:
        if "reload" in js:
            self._groups_cache.clear()
            self._mouth_cache.clear()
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

    def _switch_to(self, name: str, now: float | None = None) -> None:
        if name == self._expr:
            return
        now = time.monotonic() if now is None else now
        self._prev_expr = self._expr
        self._switch_t0 = now
        blink = SWITCH_BLINK_BY_EXPR.get(name, SWITCH_BLINK)
        self._blink_close_until = now + blink
        self._expr = name

    @staticmethod
    def _is_eye(lid: str) -> bool:
        return lid.startswith(EYE_PREFIX)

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

    def _draw_order(self, name: str, eyes_closed: bool = False) -> list[str]:
        if name == "blink":
            name = "neutral"
        entry = self._expr_cfg.get(name) or self._expr_cfg.get("neutral", {})
        order = list(entry.get("draw_order", []))
        synth = SYNTH.get(name, {})
        mouth = synth.get("mouth") or ("happy_mouth" if name == "smile" else None)
        if mouth:
            order = [(mouth if lid in MOUTH_IDS else lid) for lid in order]

        close_l = bool(synth.get("left_closed") or synth.get("both_closed")) or eyes_closed
        close_r = bool(synth.get("both_closed")) or eyes_closed
        if close_l or close_r:
            out: list[str] = []
            done_l = done_r = False
            for lid in order:
                if not self._is_eye(lid):
                    out.append(lid)
                    continue
                is_l, is_r = "eyeL" in lid, "eyeR" in lid
                if is_l and close_l:
                    if not done_l:
                        out.append("sleep_eyeL")
                        done_l = True
                    continue
                if is_r and close_r:
                    if not done_r:
                        out.append("sleep_eyeR")
                        done_r = True
                    continue
                out.append(lid)
            order = out
        return order

    def _layer(self, lid: str) -> tuple[QPixmap, float, float] | None:
        """按 id 取图层，裁到自己的 bounds 后缓存（只解码一次）。"""
        cached = self._layer_cache.get(lid)
        if cached is not None:
            return cached if cached[0] is not None else None  # type: ignore[index]
        info = self._layers.get(lid)
        if not info:
            self._layer_cache[lid] = (None, 0.0, 0.0)
            return None
        b = info["bounds"]
        x0, y0 = float(b[0]), float(b[1])
        w, h = int(b[2] - b[0] + 1), int(b[3] - b[1] + 1)
        src = QPixmap(str(self._pack / info["file"]))
        if src.isNull():
            self._layer_cache[lid] = (None, 0.0, 0.0)
            return None
        pm = QPixmap(w, h)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.drawPixmap(int(-x0), int(-y0), src)
        painter.end()
        item = (pm, x0, y0)
        self._layer_cache[lid] = item
        return item

    def _groups(self, name: str, eyes_closed: bool = False) -> dict[str, tuple[QPixmap, float, float]]:
        key = f"{name}|{'blink' if eyes_closed else 'open'}"
        cached = self._groups_cache.get(key)
        if cached is not None:
            return cached
        order = [lid for lid in self._draw_order(name, eyes_closed) if lid not in MOUTH_IDS]
        buckets: dict[str, list[str]] = {g: [] for g in GROUP_ORDER}
        for lid in order:
            buckets[self._group_of(lid)].append(lid)

        groups: dict[str, tuple[QPixmap, float, float]] = {}
        look = SYNTH.get(name, {}).get("look", (0.0, 0.0))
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
                item = self._layer(lid)
                if item is None:
                    continue
                layer, lx, ly = item
                ox = oy = 0.0
                if look != (0.0, 0.0) and lid in IRIS_IDS:
                    ox, oy = look
                painter.drawPixmap(int(lx - x0 + ox), int(ly - y0 + oy), layer)
            painter.end()
            groups[g] = (pm, x0, y0)

        if len(self._groups_cache) >= 8:
            self._groups_cache.pop(next(iter(self._groups_cache)))
        self._groups_cache[key] = groups
        return groups

    def _mouth(self, name: str) -> tuple[QPixmap, float, float] | None:
        if name in self._mouth_cache:
            return self._mouth_cache[name]
        order = self._draw_order(name)
        mouth_id = next((i for i in order if i in MOUTH_IDS), None)
        item = self._layer(mouth_id) if mouth_id else None
        scale = SYNTH.get(name, {}).get("mouth_scale", MOUTH_SCALE.get(name, 1.0))
        if item is not None and scale != 1.0:
            pm, mx, my = item
            w = max(1, int(pm.width() * scale))
            h = max(1, int(pm.height() * scale))
            big = pm.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
            item = (big, mx - (w - pm.width()) / 2.0, my - (h - pm.height()) / 2.0)
        self._mouth_cache[name] = item  # type: ignore[assignment]
        return item

    def _overlay(self, name: str) -> QPixmap | None:
        """表情可选的「换脸」贴图（整张 1024 画布，与角色对齐）。"""
        key = SYNTH.get(name, {}).get("overlay")
        if not key:
            return None
        if key in self._overlay_cache:
            return self._overlay_cache[key]  # type: ignore[return-value]
        path = self._pack / "02_表情部件" / key
        pm = QPixmap(str(path)) if path.exists() else None
        self._overlay_cache[key] = pm
        return pm

    def _tick(self) -> None:
        now = time.monotonic()
        if self._until and now >= self._until:
            self._base = "neutral"
            self._until = 0.0
            self._switch_to("neutral", now)
        if self._expr == "neutral" and now >= self._blink_close_until:
            if not self._next_blink:
                self._next_blink = now + random.uniform(BLINK_MIN, BLINK_MAX)
            if now >= self._next_blink:
                self._blink_close_until = now + BLINK_DURATION
                self._next_blink = now + random.uniform(BLINK_MIN, BLINK_MAX)
        if self._warm_queue and now >= self._warm_next:
            expr, blink = self._warm_queue.pop(0)
            self._groups(expr, blink)
            self._mouth(expr)
            self._warm_next = now + 0.06
        self._advance(now)
        self.update()

    def _advance(self, now: float) -> None:
        """推进动画相位：睡眠程度平滑过渡，周期变化也不跳帧。"""
        dt = min(0.1, max(0.0, now - self._last_adv))
        self._last_adv = now
        target = 1.0 if self._expr == "sleep" else 0.0
        k = 1.0 - math.exp(-dt / SLEEP_EASE_TAU)
        self._sleepiness += (target - self._sleepiness) * k
        sleepy = self._sleepiness

        breath_p = BREATH_PERIOD + (SLEEP_BREATH_PERIOD - BREATH_PERIOD) * sleepy
        breath_a = BREATH_AMPLITUDE + (SLEEP_BREATH_AMPLITUDE - BREATH_AMPLITUDE) * sleepy
        head_max = HEAD_ANGLE + (SLEEP_HEAD_ANGLE - HEAD_ANGLE) * sleepy
        tail_max = TAIL_ANGLE + (SLEEP_TAIL_ANGLE - TAIL_ANGLE) * sleepy

        self._breath_phase += dt * 2 * math.pi / max(0.5, breath_p)
        self._head_phase += dt * 2 * math.pi / HEAD_PERIOD
        self._tail_phase += dt * 2 * math.pi / TAIL_PERIOD

        self._breath = 1.0 + breath_a * math.sin(self._breath_phase)
        self._sway = SWAY_PIXELS * math.sin(2 * math.pi * (now - self._t0) / SWAY_PERIOD)
        self._head_a = head_max * math.sin(self._head_phase)
        self._tail_a = tail_max * math.sin(self._tail_phase + 0.8)

        target_ov = 1.0 if self._overlay(self._expr) is not None else 0.0
        self._overlay_alpha += (target_ov - self._overlay_alpha) * (
            1.0 - math.exp(-dt / OVERLAY_TAU)
        )

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, event) -> None:  # noqa: N802
        if not self.ok:
            return
        now = time.monotonic()
        p = QPainter(self)
        p.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        p.save()

        x0, y0, x1, y1 = self._bounds
        cx = (x0 + x1) / 2
        by = y1 + 1
        char_h = max(1, by - y0)

        sleepy = self._expr == "sleep"
        breath = self._breath
        sway = self._sway
        head_a = self._head_a
        tail_a = self._tail_a

        base_h = min(self.height() * 0.86, 480.0) * self._zoom
        s = base_h / char_h
        max_w = max(1.0, self.width() - 6) / max(1, x1 - x0 + 1)
        s = min(s, max_w) * breath

        p.translate(self.width() / 2 + sway, self.height() - 8)
        p.scale(s, s)
        p.translate(-cx, -by)

        eyes_closed = (not sleepy) and now < self._blink_close_until
        groups = self._groups(self._expr, eyes_closed)
        head_fade = 1.0
        if self._prev_expr is not None and HEAD_FADE > 0:
            head_fade = min(1.0, (now - self._switch_t0) / HEAD_FADE)
        for g in GROUP_ORDER:
            item = groups.get(g)
            if item is None:
                continue
            pm, gx, gy = item
            if g == "head_back":
                p.save()
                p.translate(self._neck)
                p.rotate(head_a * 0.55)
                p.translate(-self._neck.x(), -self._neck.y())
                p.drawPixmap(QPointF(gx, gy), pm)
                p.restore()
            elif g == "head_front":
                p.save()
                p.translate(self._neck)
                p.rotate(head_a)
                p.translate(-self._neck.x(), -self._neck.y())
                # 先画新头部打底（保证不透明），再把旧头部按 1-p 叠上去：
                # 眼睛从旧到新就是「慢慢合上/睁开」，其它部分完全重合看不出
                p.drawPixmap(QPointF(gx, gy), pm)
                if self._prev_expr is not None and head_fade < 1.0:
                    prev_groups = self._groups(self._prev_expr, False).get("head_front")
                    if prev_groups is not None:
                        p.setOpacity(1.0 - head_fade)
                        p.drawPixmap(QPointF(prev_groups[1], prev_groups[2]), prev_groups[0])
                        p.setOpacity(1.0)
                p.restore()
            elif g == "tail":
                p.save()
                p.translate(self._tail_pivot)
                p.rotate(tail_a)
                p.translate(-self._tail_pivot.x(), -self._tail_pivot.y())
                p.drawPixmap(QPointF(gx, gy), pm)
                p.restore()
            else:
                p.drawPixmap(QPointF(gx, gy), pm)

        # 害羞：有专属贴图就用贴图，没有才用程序画的渐变红晕
        if SYNTH.get(self._expr, {}).get("blush") and self._overlay(self._expr) is None:
            p.save()
            p.translate(self._neck)
            p.rotate(head_a)
            p.translate(-self._neck.x(), -self._neck.y())
            p.setPen(Qt.PenStyle.NoPen)
            cs = self._cs
            ry = float(self._blush_r[1])
            rx = float(self._blush_r[0])
            centers = self._blush or [(223.0 * cs, 196.0 * cs), (291.0 * cs, 196.0 * cs)]
            for bx, by in centers:
                grad = QRadialGradient(QPointF(float(bx), float(by)), rx)
                grad.setColorAt(0.0, QColor(255, 120, 145, 125))
                grad.setColorAt(0.55, QColor(255, 120, 145, 70))
                grad.setColorAt(1.0, QColor(255, 120, 145, 0))
                p.setBrush(grad)
                p.drawEllipse(QPointF(float(bx), float(by)), rx, ry)
            p.restore()

        # 嘴巴：换表情时交叉淡入淡出
        fade = 1.0
        if self._prev_expr is not None:
            fade = min(1.0, (now - self._switch_t0) / MOUTH_FADE)
        p.save()
        p.translate(self._neck)
        p.rotate(head_a)
        p.translate(-self._neck.x(), -self._neck.y())
        if self._prev_expr is not None and fade < 1.0:
            old = self._mouth(self._prev_expr)
            if old is not None:
                ox, oy = self._mouth_off.get(self._prev_expr, (0.0, 0.0))
                p.setOpacity(1.0 - fade)
                p.drawPixmap(QPointF(old[1] + ox, old[2] + oy), old[0])
        cur = self._mouth(self._expr)
        if cur is not None:
            cx_off, cy_off = self._mouth_off.get(self._expr, (0.0, 0.0))
            p.setOpacity(fade if self._prev_expr is not None else 1.0)
            p.drawPixmap(QPointF(cur[1] + cx_off, cur[2] + cy_off), cur[0])
        p.setOpacity(1.0)
        p.restore()

        # 换脸：整体贴图渐入渐出（例如害羞脸模）
        if self._overlay_alpha > 0.01:
            ov = self._overlay(self._expr)
            if ov is not None:
                p.save()
                p.translate(self._neck)
                p.rotate(head_a)
                p.translate(-self._neck.x(), -self._neck.y())
                p.setOpacity(min(1.0, self._overlay_alpha))
                p.drawPixmap(0, 0, ov)
                p.setOpacity(1.0)
                p.restore()

        if self._prev_expr is not None and fade >= 1.0 and head_fade >= 1.0:
            self._prev_expr = None

        p.restore()   # 回到控件坐标，气泡不受角色缩放影响
        head_top = self.height() - 8 - char_h * s
        self._draw_bubble(p, head_top)
        p.end()

    def _draw_bubble(self, p: QPainter, head_top: float) -> None:  # noqa: C901
        text = self._bubble_text
        if not text:
            return
        now = time.monotonic()
        el = now - self._bubble_t0
        if el >= self._bubble_dur + BUBBLE_FADE:
            self._bubble_text = ""
            return

        shown = text
        if el * BUBBLE_CPS < len(text):
            shown = text[: max(1, int(el * BUBBLE_CPS))]

        alpha = 1.0
        if el < 0.12:
            alpha = el / 0.12
        elif el > self._bubble_dur:
            alpha = max(0.0, 1.0 - (el - self._bubble_dur) / BUBBLE_FADE)
        if alpha <= 0.01:
            return

        p.save()
        p.setOpacity(min(1.0, alpha))
        font = QFont(self.font())
        if font.pointSizeF() < 9.0:
            font.setPointSizeF(9.5)
        p.setFont(font)
        fm = QFontMetrics(font)

        max_w = max(120.0, min(self.width() - 16.0, 320.0))
        measure = fm.boundingRect(
            QRect(0, 0, int(max_w - 24), 2000), Qt.TextFlag.TextWordWrap, text
        )
        w = min(max_w, max(90.0, measure.width() + 26.0))
        h = measure.height() + 22.0
        x = (self.width() - w) / 2.0
        y = max(6.0, head_top - h - 16.0)

        path = QPainterPath()
        path.addRoundedRect(QRectF(x, y, w, h), 10.0, 10.0)
        tip_y = head_top - 4.0
        if tip_y > y + h + 4.0:
            tail = QPainterPath()
            tail.moveTo(x + w / 2 - 7.0, y + h - 1.0)
            tail.lineTo(x + w / 2, tip_y)
            tail.lineTo(x + w / 2 + 7.0, y + h - 1.0)
            tail.closeSubpath()
            path = path.united(tail)

        p.setPen(QPen(QColor(BUBBLE_EDGE), 1.4))
        p.setBrush(QColor(255, 255, 255, 245))
        p.drawPath(path)
        p.setPen(QColor(BUBBLE_INK))
        p.drawText(
            QRectF(x + 12.0, y + 11.0, w - 24.0, h - 22.0),
            int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft),
            shown,
        )
        p.restore()

    # ------------------------------------------------------------ 交互
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
