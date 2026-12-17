# -*- coding: utf-8 -*-
"""大肥鱼工作台 v0.8.2（PyQt5 版）

布局：
    左栏  女仆区：大肥鱼（Qt 原生分层合成，呼吸/晃头/摆尾/表情）+ 头顶气泡说话
    中间  输入 / 计算区（预留）
    右边  输出 / 结果区（预留）

形象：`pet_view.py` 读取 `assets/pet_parts/` 的分件（透明 PNG + layer_order.json），
按表情合成整图并做程序动画；不依赖 QtWebEngine。经典雪碧图与骨骼版见 `archive/`。

运行：
    python fatfish_app.py           正常启动
    python fatfish_app.py --demo    启动后自动说一句（截图/自测用）

快捷键：回车 说话 / F5 重载形象 / Esc 退出当前功能或窗口
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
import time
from pathlib import Path

from PyQt5.QtCore import (
    QAbstractAnimation, QEasingCurve, QObject, QParallelAnimationGroup,
    QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal,
)
from PyQt5.QtGui import (
    QColor, QCursor, QFont, QFontMetrics, QIcon, QKeySequence, QLinearGradient,
    QPainter, QPainterPath, QPen, QPixmap, QRadialGradient,
)
from PyQt5.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow,
    QPushButton, QSizePolicy, QSplashScreen, QStackedWidget, QStatusBar, QTextBrowser,
    QVBoxLayout, QWidget, QMenu, QShortcut,
)

from clearance_page import ClearancePage
from insulation_page import InsulationPage
from grounding_page import GroundingPage
from grounding_design_page import GroundingDesignPage

try:  # 分层合成「动效版」：纯 Qt 绘制，无需 QtWebEngine
    from pet_view import WhalePetWidget
except Exception:  # noqa: BLE001
    WhalePetWidget = None

try:  # 单张立绘「新版形象」：assets/pet_flat/<state>.png
    from pet_flat import FlatPetWidget
except Exception:  # noqa: BLE001
    FlatPetWidget = None

if sys.platform == "win32":
    UI_FONT = "Microsoft YaHei UI"
elif sys.platform == "darwin":
    UI_FONT = "PingFang SC"
else:
    UI_FONT = "Noto Sans CJK SC"
def _app_dir() -> Path:
    """打包成 exe 后以 exe 所在目录为准，否则用脚本目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = _app_dir()
ASSET_DIR = APP_DIR / "assets"
if not ASSET_DIR.is_dir():
    # 单文件打包时资源被解到临时目录，同时允许 exe 旁边放 assets 覆盖内置图
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        ASSET_DIR = Path(bundled) / "assets"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

INK = "#1B3A38"
MUTED = "#6F8F8C"
BUBBLE_EDGE = "#7FC9C5"

# 点她 / 按回车时轮流说的台词
LINES = [
    "哼，主人终于想起我了？",
    "戳我一下，算加班费的哦。",
    "净距还没算呢，别摸鱼。",
    "海拔变了就得重算，别偷懒。",
    "10kV 勾上了没？",
    "赛博小鱼干，来一根？",
    "规范记不住就点右边。",
    "我站一天了，有活就说。",
    "算完记得导出，别手抄。",
    "有活就说话，没活我待机。",
]

# 被叫醒时随机说一句
WAKE_LINES = [
    "嗯……？我睡着了？主人你怎么不叫我。",
    "唔……几点了……哦，是主人啊。",
    "哼，才不是睡迷糊了，我是在闭目养神。",
]

IDLE_SLEEP_S = 300.0  # 闲置多久打盹（秒）
IDLE_THINK_S = 30.0   # 闲置多久开始发呆（think 表情）
PET_ZOOM_HOME = 1.0   # 首页（卡片 460 宽）再小一号
PET_ZOOM_MODULE = 0.8  # 进功能页（卡片 240 宽）缩到原来的 0.8

class MainWindow(QMainWindow):
    CARD_WIDE = 460
    CARD_NARROW = 240

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("大肥鱼工作台")
        self.resize(1280, 800)
        self.setMinimumSize(1100, 720)
        self._speak_count = 0
        self._line_index = 0
        self._asleep = False
        self._last_interact = time.monotonic()
        self._next_think_at = IDLE_THINK_S
        self._calc_prefix = ""
        self._module_open = False
        self._card_anim = None

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())

        body = QHBoxLayout()
        body.setContentsMargins(18, 14, 18, 8)
        body.setSpacing(14)
        self.card = self._build_left_card()
        body.addWidget(self.card, 0)
        body.addWidget(self._build_function_area(), 1)
        root.addLayout(body, 1)

        self.status = QStatusBar()
        self.status.setSizeGripEnabled(False)
        self.status.setFixedHeight(30)
        self.setStatusBar(self.status)
        self.status.showMessage("就绪 · 点一下左边的女仆，或者按回车键")

        QShortcut(QKeySequence("Return"), self, activated=self._speak)
        QShortcut(QKeySequence("F5"), self, activated=self._restart_pet)
        QShortcut(QKeySequence("Esc"), self, activated=self._on_esc)
        # 调试：Ctrl+Alt+Y 切睡眠 / 叫醒
        QShortcut(QKeySequence("Ctrl+Alt+Y"), self, activated=self._toggle_sleep_debug)

        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(30_000)
        self._idle_timer.timeout.connect(self._check_idle)
        self._idle_timer.start()

    # ------------------------------------------------------------ 布局
    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        header.setFixedHeight(64)
        lay = QHBoxLayout(header)
        lay.setContentsMargins(22, 0, 22, 0)
        lay.setSpacing(10)

        title = QLabel("大肥鱼 · 工作台")
        title.setObjectName("title")
        version = QLabel("赛博女仆 v0.8.2 · PyQt5")
        version.setObjectName("version")
        version.setContentsMargins(0, 8, 0, 0)
        self.header_hint = QLabel("点左边的女仆说话 · 右侧选功能")
        self.header_hint.setObjectName("headerHint")

        lay.addWidget(title)
        lay.addWidget(version)
        lay.addStretch(1)
        lay.addWidget(self.header_hint)
        return header

    def _build_left_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(460)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(0)

        self._apply_icon()

        # 形象：优先用新版单张立绘（assets/pet_flat），没有再回落老分件（assets/pet_parts）
        flat_dir = ASSET_DIR / "pet_flat"
        if FlatPetWidget is not None and flat_dir.is_dir():
            self.whale = FlatPetWidget(flat_dir)
        else:
            self.whale = WhalePetWidget(ASSET_DIR / "pet_parts") if WhalePetWidget else None
        live_ok = self.whale is not None and getattr(self.whale, "ok", False)
        if live_ok:
            lay.addWidget(self.whale, 1)
            self.whale.clicked.connect(self._on_pet_click)
            self.whale.setContextMenuPolicy(Qt.CustomContextMenu)
            self.whale.customContextMenuRequested.connect(self._pet_menu)
            self.whale.set_zoom(PET_ZOOM_HOME)
            self.whale.start()
        else:
            hint = QLabel("形象不可用\n缺少 assets/pet_flat 或 assets/pet_parts")
            hint.setAlignment(Qt.AlignCenter)
            hint.setStyleSheet(f"color:#6F8F8C; font:13px '{UI_FONT}';")
            lay.addWidget(hint, 1)
        return card

    # ------------------------------------------------------------ 说话
    def _say(self, text: str, word: str = "smile") -> None:
        """让她做个动作，并在头顶气泡里说一句。"""
        self._touch()
        if self.whale is not None and getattr(self.whale, "ok", False):
            self.whale.do(word)
            self.whale.say(text)
        self._on_spoke(text)

    def _speak(self) -> None:
        if self._asleep:
            # 睡着时按回车也是先叫醒，顺便听她嘟囔一句
            self._wake_up()
            return
        line = LINES[self._line_index % len(LINES)]
        self._line_index += 1
        self._say(line, "smile")

    # ------------------------------------------------------------ 情绪 / 闲置
    # 只留三态：算完 happy、算着 thinking、出错 worried
    MOOD_WORD = {"ok": "smile", "busy": "neutral", "fail": "angry"}

    def _mood(self, kind: str) -> None:
        word = self.MOOD_WORD.get(kind)
        if word and self.whale is not None and getattr(self.whale, "ok", False):
            self.whale.do(word)
        self._touch()

    def _on_calc_done(self, tables: int) -> None:
        # 不单独说一句：攒着，等下面那段规范播报一起说出来（老的报规范优先）
        self._calc_prefix = f"算完了，{tables} 张表。"
        self._mood("ok")

    def _on_level_done(self, tables: int) -> None:
        self._calc_prefix = f"算完了，{tables} 张表。"
        self._mood("ok")

    def _on_calc_failed(self, reason: str) -> None:
        self._mood("fail")
        self._say("这组数算不出来，主人看看输入。", "angry")

    def _on_pet_click(self) -> None:
        if self._asleep:
            # 睡着时点一下：叫醒，并嘟囔一句
            self._wake_up()
            return
        self._touch()
        line = LINES[self._line_index % len(LINES)]
        self._line_index += 1
        # 偶尔换点花样：眨眼 / 害羞 / 微笑
        roll = random.random()
        word = ("bowl" if roll < 0.10 else ("pout" if roll < 0.20 else ("shy" if roll < 0.30 else ("sigh" if roll < 0.38 else "smile"))))
        self._say(line, word)

    def _touch(self) -> None:
        """记一次互动；睡着的话叫醒（醒来先打哈欠，不说话）。"""
        self._last_interact = time.monotonic()
        self._next_think_at = IDLE_THINK_S
        if self._asleep:
            self._asleep = False
            if self.whale is not None and getattr(self.whale, "ok", False):
                self.whale.do("neutral")   # 醒来回到常态（新版没有哈欠帧）
            self.status.showMessage("她醒了")

    def _wake_up(self) -> None:
        """被叫醒：打哈欠 + 随机嘟囔一句。"""
        was_asleep = self._asleep
        self._touch()
        if not was_asleep:
            return
        line = random.choice(WAKE_LINES)
        if self.whale is not None and getattr(self.whale, "ok", False):
            self.whale.say(line)
        self._on_spoke(line)

    def _check_idle(self) -> None:
        """闲置：先发呆（think），久了再打盹；点一下或按回车醒。"""
        if self._asleep or self.whale is None or not getattr(self.whale, "ok", False):
            return
        idle = time.monotonic() - self._last_interact
        if idle < IDLE_SLEEP_S:
            if idle >= self._next_think_at:
                # 闲久了端着碗讨投喂，几秒后自己放回去
                self.whale.do("bowl")
                QTimer.singleShot(6500, self._back_to_neutral)
                self._next_think_at = idle + 120.0
            return
        self.whale.do("sleep")
        self._asleep = True
        self.status.showMessage("她睡着了 · 点一下或按回车叫醒")

    def _back_to_neutral(self) -> None:
        """从端碗之类的临时动作回到常态（睡着时不动）。"""
        if self._asleep or self.whale is None or not getattr(self.whale, "ok", False):
            return
        self.whale.do("neutral")

    def _toggle_sleep_debug(self) -> None:
        """调试快捷键 Ctrl+Alt+Y：在「睡着 / 叫醒」之间切换。"""
        if self.whale is None or not getattr(self.whale, "ok", False):
            return
        if self._asleep:
            self._wake_up()
            self.status.showMessage("调试：她醒了")
        else:
            self._asleep = True
            self.whale.do("sleep")
            self.status.showMessage("调试：进入睡眠")
        self._last_interact = time.monotonic()
        self._next_think_at = IDLE_THINK_S

    def _pet_menu(self, pos) -> None:
        """在女仆身上右键：睡眠切换。"""
        if self.whale is None:
            return
        menu = QMenu(self)
        sleep_act = menu.addAction("睡觉 / 叫醒（Ctrl+Alt+Y）")
        sleep_act.triggered.connect(self._toggle_sleep_debug)
        menu.exec(self.whale.mapToGlobal(pos))

    def _build_function_area(self) -> QFrame:
        box = QFrame()
        box.setObjectName("fnArea")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_home_page())
        self.clearance_page = ClearancePage()
        self.clearance_page.closed.connect(self.close_module)
        self.clearance_page.spoke.connect(self._queue_speech)
        self.clearance_page.working.connect(lambda: self._mood("busy"))
        self.clearance_page.computed.connect(self._on_calc_done)
        self.clearance_page.failed.connect(self._on_calc_failed)
        self.stack.addWidget(self.clearance_page)
        self.insulation_page = InsulationPage()
        self.insulation_page.closed.connect(self.close_module)
        self.insulation_page.spoke.connect(self._queue_speech)
        self.insulation_page.working.connect(lambda: self._mood("busy"))
        self.insulation_page.computed.connect(self._on_level_done)
        self.insulation_page.failed.connect(self._on_calc_failed)
        self.stack.addWidget(self.insulation_page)
        self.grounding_page = GroundingPage()
        self.grounding_page.closed.connect(self.close_module)
        self.grounding_page.spoke.connect(self._queue_speech)
        self.grounding_page.working.connect(lambda: self._mood("busy"))
        self.stack.addWidget(self.grounding_page)
        self.grounding_design_page = GroundingDesignPage()
        self.grounding_design_page.closed.connect(self.close_module)
        self.grounding_design_page.spoke.connect(self._queue_speech)
        self.grounding_design_page.working.connect(lambda: self._mood("busy"))
        self.stack.addWidget(self.grounding_design_page)
        self.stack.addWidget(self._build_about_page())
        lay.addWidget(self.stack)
        return box

    def _build_home_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 8, 20, 8)
        lay.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel("功能面板")
        title.setObjectName("panelTitle")
        sub = QLabel("先做一个小测试，后面继续加")
        sub.setObjectName("panelSub")
        sub.setContentsMargins(0, 7, 0, 0)
        head.addWidget(title)
        head.addWidget(sub)
        head.addStretch(1)
        lay.addLayout(head)

        grid = QGridLayout()
        grid.setSpacing(12)
        grid.setContentsMargins(0, 0, 0, 0)

        self.clearance_btn = self._fn_card("净距计算", "配电装置海拔修正", self.open_clearance)
        self.insulation_btn = self._fn_card("绝缘水平", "Q/GDW 13001-2025", self.open_insulation)
        self.grounding_btn = self._fn_card("入地电流计算", "站内单相接地 I_G", self.open_grounding)
        self.design_btn = self._fn_card("接地设计", "允许值 · 地网 · 降阻 · 电位差", self.open_design)
        self.about_btn = self._fn_card("关于", "版本 · 版权 · 制作", self.open_about)

        for col, widget in enumerate((self.clearance_btn, self.insulation_btn,
                                      self.grounding_btn, self.design_btn)):
            grid.addWidget(widget, 0, col)
            grid.setColumnStretch(col, 1)
        grid.addWidget(self.about_btn, 1, 0)

        lay.addLayout(grid)
        lay.addStretch(1)
        return page

    def _fn_card(self, title: str, sub: str, slot=None, enabled: bool = True) -> QPushButton:
        """功能卡：上标题、下说明，居中偏左；点整块都能进。"""
        btn = QPushButton()
        btn.setObjectName("fnBtn" if enabled else "fnBtnDisabled")
        btn.setCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor)
        btn.setEnabled(enabled)
        btn.setFixedHeight(78)
        btn.setMinimumWidth(120)
        btn.setToolTip(f"{title} · {sub}")
        btn.setAccessibleName(f"{title} {sub}")
        box = QVBoxLayout(btn)
        box.setContentsMargins(14, 10, 12, 9)
        box.setSpacing(3)
        lab_t = QLabel(title)
        lab_t.setObjectName("fnTitle")
        lab_s = QLabel(sub)
        lab_s.setObjectName("fnSub")
        for lab in (lab_t, lab_s):
            lab.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        box.addWidget(lab_t)
        box.addWidget(lab_s)
        box.addStretch(1)
        if enabled and slot is not None:
            btn.clicked.connect(slot)
        return btn

    def _build_about_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 8, 20, 12)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel("关于")
        title.setObjectName("panelTitle")
        sub = QLabel("版本 / 版权 / 制作")
        sub.setObjectName("panelSub")
        sub.setContentsMargins(0, 7, 0, 0)
        back = QPushButton("退出")
        back.setObjectName("backBtn")
        back.setFixedSize(86, 32)
        back.setCursor(Qt.PointingHandCursor)
        back.clicked.connect(self.close_module)
        head.addWidget(title)
        head.addWidget(sub)
        head.addStretch(1)
        head.addWidget(back)
        lay.addLayout(head)

        box = QTextBrowser()
        box.setObjectName("aboutBox")
        box.setOpenExternalLinks(True)
        box.setFont(QFont(UI_FONT, 11))
        box.document().setDefaultStyleSheet("a { color: #006E6B; text-decoration: none; }")
        box.setHtml(ABOUT_HTML)
        lay.addWidget(box, 1)
        return page

    # ------------------------------------------------------------ 界面切换
    def open_clearance(self) -> None:
        if self._module_open:
            return
        self._module_open = True
        self._module_name = "净距计算"
        self.stack.setCurrentIndex(1)
        self._animate_card(self.CARD_NARROW)
        if self.whale is not None:
            self.whale.set_zoom(PET_ZOOM_MODULE)
        self.header_hint.setText("净距计算 · 选电压、调海拔，右侧出表")
        self.status.showMessage("已打开「净距计算」 · 勾选电压和场所后自动出表")
        self._mood("busy")

    def open_insulation(self) -> None:
        if self._module_open:
            return
        self._module_open = True
        self._module_name = "绝缘水平"
        self.stack.setCurrentIndex(2)
        self._animate_card(self.CARD_NARROW)
        if self.whale is not None:
            self.whale.set_zoom(PET_ZOOM_MODULE)
        self.header_hint.setText("设备绝缘水平 · 选电压、调海拔，右侧出表")
        self.status.showMessage("已打开「设备绝缘水平」 · Q/GDW 13001-2025")
        self._mood("busy")

    def open_grounding(self) -> None:
        if self._module_open:
            return
        self._module_open = True
        self._module_name = "入地电流计算"
        self.stack.setCurrentIndex(3)
        self._animate_card(self.CARD_NARROW)
        if self.whale is not None:
            self.whale.set_zoom(PET_ZOOM_MODULE)
        self.header_hint.setText("入地电流计算 · I_G（站内单相接地）")
        self.status.showMessage("已打开「入地电流计算」 · 填参数自动出 I_G")
        self._mood("busy")

    def open_design(self) -> None:
        if self._module_open:
            return
        self._module_open = True
        self._module_name = "接地设计"
        self.stack.setCurrentIndex(4)
        self._animate_card(self.CARD_NARROW)
        if self.whale is not None:
            self.whale.set_zoom(PET_ZOOM_MODULE)
        self.header_hint.setText("接地设计 · 允许值 → 地网 → 降阻 → 接触/跨步")
        self.status.showMessage("已打开「接地设计」 · 填参数自动算")
        self._mood("busy")

    def open_about(self) -> None:
        if self._module_open:
            return
        self._module_open = True
        self._module_name = "关于"
        self.stack.setCurrentIndex(5)
        self._animate_card(self.CARD_NARROW)
        if self.whale is not None:
            self.whale.set_zoom(PET_ZOOM_MODULE)
        self.header_hint.setText("关于 · 版本、版权与制作者")
        self.status.showMessage("已打开「关于」 · 点右上角「退出」返回")
        self._mood("busy")

    # ------------------------------------------------------------ 说话
    def _queue_speech(self, text: str) -> None:
        """整段一次说完（多条时用换行拼在一起）；「算完了」并到这段的最前面。"""
        if not text:
            return
        if self._calc_prefix:
            text = f"{self._calc_prefix}\n{text}"
            self._calc_prefix = ""
        self._say(text)

    def close_module(self) -> None:
        if not self._module_open:
            return
        name = getattr(self, "_module_name", "功能")
        self._module_open = False
        self.stack.setCurrentIndex(0)
        self._animate_card(self.CARD_WIDE)
        if self.whale is not None:
            self.whale.set_zoom(PET_ZOOM_HOME)
        self.header_hint.setText("点左边的女仆说话 · 右侧选功能")
        self.status.showMessage(f"已退出「{name}」 · 回到功能面板")

    def _animate_card(self, target: int) -> None:
        group = QParallelAnimationGroup(self)
        for prop in (b"minimumWidth", b"maximumWidth"):
            anim = QPropertyAnimation(self.card, prop, group)
            anim.setDuration(260)
            anim.setStartValue(self.card.width())
            anim.setEndValue(target)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            group.addAnimation(anim)
        group.start(QAbstractAnimation.DeleteWhenStopped)
        group.finished.connect(lambda: self.card.setFixedWidth(target))
        self._card_anim = group

    def _on_esc(self) -> None:
        if self._module_open:
            self.close_module()
        else:
            self.close()

    def closeEvent(self, event) -> None:  # noqa: N802
        """退出时把动效版的本地服务器关掉，别留后台线程。"""
        if self.whale is not None:
            try:
                self.whale.close()
            except Exception:  # noqa: BLE001
                pass
        super().closeEvent(event)

    # ------------------------------------------------------------ 事件
    def _on_spoke(self, text: str) -> None:
        self._speak_count += 1
        self.status.showMessage(f"已对话 {self._speak_count} 次 · 最近一句：{text}")
        if self._speak_count == 1 and not self._module_open:
            self.header_hint.setText("按回车也能让她说话 · 右侧选功能")

    def _restart_pet(self) -> None:
        """F5：整只形象重新加载（换过素材后不必重启程序）。"""
        if self.whale is None or not getattr(self.whale, "ok", False):
            self.status.showMessage("形象不可用：缺 assets/pet_parts 分件")
            return
        self.whale.run_js("location.reload()")
        self.status.showMessage("形象已重新加载")

    def _apply_icon(self) -> None:
        square = ASSET_DIR / "fatfish_icon.png"
        if square.is_file():
            icon = QPixmap(str(square))
            if not icon.isNull():
                self.setWindowIcon(QIcon(icon))


ABOUT_HTML = """
<h2 style="color:#1B3A38; margin-bottom:2px;">大肥鱼工作台</h2>
<p style="color:#6F8F8C; margin-top:0;">赛博女仆 · 本地桌面小工具　v0.8.2</p>
<hr style="border:none; border-top:1px solid #D3E7E5;">
<p><b style="color:#1B3A38;">制 作</b><br>
<span style="color:#477C79;">大肥鱼（AI 赛博女仆）</span> — 代码、界面、形象接入<br>
<span style="color:#477C79;">传说圣剑使</span> — 需求、方向与验收（主人）</p>
<p><b style="color:#1B3A38;">技术栈</b><br>
Python 3.8+ · PyQt5 5.15（<b>不含 QtWebEngine</b>，Win7 及以上都能跑）<br>
形象走两套渲染：优先用<b>新版单张立绘</b>（<code>assets/pet_flat/</code>，6 个状态整图切换 +
呼吸缩放 / 微摆 / 轻浮 / 气泡）；取不到时回落老的<b>分层合成</b>
（<code>assets/pet_parts/</code>，42 层透明分件）</p>
<p><b style="color:#1B3A38;">本版功能</b><br>
· 点击互动 —— 台词 + 随机表情（笑 / 委屈 / 害羞 / 无奈 / 端碗讨投喂）<br>
· 说话气泡 —— 打字机 + 圆角气泡；算完先报「算完了，N 张表。」<br>
· 表情系统 —— 常态 / 笑 / 委屈 / 害羞 / 无奈 / 生气 / 端碗 / 睡着，临时表情 3 秒后自己收回常态<br>
· 闲置 —— 2 分钟端碗讨投喂、5 分钟打盹，点一下叫醒（Ctrl+Alt+Y 也能切）<br>
· 启动页 —— 打开时先显示立绘，等主界面加载完成后再整体切换到主界面</p>
<p><b style="color:#1B3A38;">角色素材</b><br>
新版形象：B 站 UP <b>「ZipZipPipe」</b>、<b>「这个刀子真甜」</b><br>
表情差分：在新版立绘上用 即梦（Seedream 5.5）做局部重绘生成，只改眼睛与嘴，其余像素保持原样<br>
旧版分件（<code>assets/pet_parts/</code>）：角色原设 <b>「溟月」（上善无形）</b>，
DeepSeek 女仆装二创参考 <b>ZipZipPipe</b>，出自
<a href="https://github.com/Pal-AI-Lab/Coopanion">Coopanion</a>（Pal-AI-Lab）的「DeepSeek 大肥鱼」。
围裙上的标志是 <b>DeepSeek 图形商标</b>，商标归其所有者，不代表任何背书。</p>
<p><b style="color:#1B3A38;">说 明</b><br>
本程序仅供私人使用，不对外发布或销售。<br>
经典雪碧图版已封存（仅本地保留，不进仓库、不进 exe）。<br>
计算依据：DL/T 5352-2018 / GB 50053-2013 / Q/GDW 13001-2025。</p>
"""


STYLE = """
QWidget#central { background: #F0F8F7; }
QFrame#header { background: #006E6B; }
QLabel#title { color: #FFFFFF; font-family: "Microsoft YaHei UI"; font-size: 17pt; font-weight: 600; }
QLabel#version { color: #A9D8D5; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QLabel#headerHint { color: #D6EDEB; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QFrame#card { background: transparent; border-radius: 14px; }
QFrame#fnArea { background: transparent; }
QLabel#panelTitle { color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 14pt; font-weight: 600; }
QLabel#panelSub { color: #6F8F8C; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QPushButton#fnBtn { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 14px; color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 12pt; text-align: left; padding-left: 20px; }
QPushButton#fnBtn:hover { background: #F1F9F8; border-color: #7FC9C5; }
QPushButton#fnBtn:pressed { background: #E3F4F2; }
QPushButton#fnBtnDisabled { background: #FAFDFD; border: 1px dashed #E2EFEE; border-radius: 14px; color: #B4CFCC; font-family: "Microsoft YaHei UI"; font-size: 11pt; text-align: left; padding-left: 20px; }
QPushButton#fnBtn { text-align: left; padding: 0px; }
QPushButton#fnBtn QLabel#fnTitle { color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 11.5pt; font-weight: 600; background: transparent; }
QPushButton#fnBtn QLabel#fnSub { color: #6F8F8C; font-family: "Microsoft YaHei UI"; font-size: 9.5pt; background: transparent; }
QPushButton#fnBtnDisabled QLabel#fnTitle { color: #B4CFCC; font-family: "Microsoft YaHei UI"; font-size: 11.5pt; font-weight: 600; background: transparent; }
QPushButton#fnBtnDisabled QLabel#fnSub { color: #C6DBD8; font-family: "Microsoft YaHei UI"; font-size: 9.5pt; background: transparent; }
QPushButton#backBtn { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 9px; color: #477C79; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QPushButton#backBtn:hover { background: #F1F9F8; border-color: #7FC9C5; color: #1B3A38; }
QPushButton#backBtn:pressed { background: #E3F4F2; }
QTextBrowser#aboutBox { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 12px; padding: 14px 16px; color: #4F8481; font-family: "Microsoft YaHei UI"; font-size: 10.5pt; selection-background-color: #BEE6E3; selection-color: #1B3A38; }
QListWidget#voltList { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 10px; padding: 6px; color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QListWidget#voltList::item { padding: 5px 2px; }
QListWidget#voltList::item:hover { background: #F1F9F8; }
QListWidget#voltList::item:selected { background: #E5F4F2; color: #1B3A38; }
QTableWidget#clearTable, QTableWidget#levelTable { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 10px; gridline-color: #E6F2F1; color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QComboBox#placeCombo { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 9px; color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 10pt; padding: 4px 8px; }
QComboBox#placeCombo::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView { background: #FFFFFF; border: 1px solid #D3E7E5; color: #1B3A38; selection-background-color: #E5F4F2; selection-color: #1B3A38; outline: none; }
QComboBox#placeCombo QAbstractItemView { background: #FFFFFF; border: 1px solid #D3E7E5; selection-background-color: #E5F4F2; selection-color: #1B3A38; }
QLabel#tableCaption { color: #4F8481; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QPushButton#toolBtn { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 9px; color: #477C79; font-family: "Microsoft YaHei UI"; font-size: 10pt; padding: 0 12px; }
QPushButton#toolBtn:hover { background: #F1F9F8; border-color: #7FC9C5; color: #1B3A38; }
QPushButton#toolBtn:pressed { background: #E3F4F2; }
QPushButton#toolBtn:disabled { background: #FAFDFD; border-color: #E9F1F7; color: #B4CFCC; }
QPushButton#stepBtn { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 9px; color: #477C79; font-family: "Microsoft YaHei UI"; font-size: 14pt; font-weight: 600; padding-bottom: 2px; }
QPushButton#stepBtn:hover { background: #F1F9F8; border-color: #7FC9C5; color: #1B3A38; }
QPushButton#stepBtn:pressed { background: #E3F4F2; }
QSpinBox#altSpin { background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 9px; color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 10pt; padding: 4px 6px; selection-background-color: #BEE6E3; selection-color: #1B3A38; }
QPlainTextEdit#notes { background: #FAFDFD; border: 1px solid #E2EFEE; border-radius: 10px; color: #4F8481; font-family: "Microsoft YaHei UI"; font-size: 9.5pt; }
QStatusBar { background: #E5F4F2; border-top: 1px solid #DCEBF5; color: #4F8481; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QStatusBar QLabel { color: #4F8481; font-family: "Microsoft YaHei UI"; font-size: 10pt; padding-left: 6px; }
QStatusBar::item { border: none; }
QPushButton#animBtn { background: #F1F9F8; border: 1px solid #7FC9C5; border-radius: 10px; color: #3A6B8C; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QPushButton#animBtn:hover { background: #E8F6FF; border-color: #6FC7EC; }
QPushButton#animBtn:pressed { background: #D9EEFF; }
QPushButton#animBtn:disabled { background: #FAFDFD; border: 1px dashed #E2EFEE; color: #B9CEDA; }
"""

# 字体名按平台替换（Windows 用雅黑，macOS 用苹方，Linux 用思源黑体）
STYLE = STYLE.replace("Microsoft YaHei UI", UI_FONT)

def _make_splash(app: QApplication) -> QSplashScreen | None:
    """读 assets/splash.jpg（或 .png），居中显示（约屏幕宽 62%，上限 1100）。

    主窗在加载期间会用「和启动页一样大」的尺寸显示在它下面，所以启动页边缘不会露出主窗。
    """
    path = None
    for name in ("splash.jpg", "splash.png"):
        p = ASSET_DIR / name
        if p.is_file():
            path = p
            break
    if path is None:
        return None
    src = QPixmap(str(path))
    if src.isNull():
        return None
    screen = app.primaryScreen()
    avail = screen.availableGeometry() if screen is not None else QRect(0, 0, 1600, 900)
    target_w = max(560, min(1100, int(avail.width() * 0.62)))
    pm = src.scaledToWidth(target_w, Qt.SmoothTransformation)

    splash = QSplashScreen(
        pm, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint
    )
    splash.move(avail.center() - splash.rect().center())
    splash.show()
    app.processEvents()
    return splash


class _SplashCloser(QObject):
    """主窗已经整屏显示后，稍等一拍再撤启动页。"""

    def __init__(self, splash: QSplashScreen | None, window) -> None:
        super().__init__(window)
        self._splash = splash
        QTimer.singleShot(140, self._close)

    def _close(self) -> None:
        splash = self._splash
        self._splash = None
        if splash is not None:
            try:
                splash.close()
                splash.deleteLater()
            except RuntimeError:   # 对象已被销毁
                pass


def _ensure_qt_plugins() -> None:
    """Qt5 在「含中文的安装路径」下找不到 platform 插件，窗口直接起不来。

    实测：C:\\Users\\<中文名>\\... 下的 PyQt5，QLibraryInfo.PluginsPath 返回错误路径；
    ASCII 路径正常。用 QT_PLUGIN_PATH 显式指定即可（os.environ 走宽字符，中文没问题）。
    打包后 PyQt5.__file__ 指向 _internal 里，这段同样生效。
    """
    if os.environ.get("QT_PLUGIN_PATH"):
        return
    try:
        import PyQt5
        plug = Path(PyQt5.__file__).resolve().parent / "Qt5" / "plugins"
        if plug.is_dir():
            os.environ["QT_PLUGIN_PATH"] = str(plug)
    except Exception:  # noqa: BLE001
        pass


def main() -> None:
    _ensure_qt_plugins()
    # PyQt5 不会自动开高 DPI；必须在 QApplication 之前设，否则 Win7/10 上字会糊
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("大肥鱼工作台")
    app.setStyleSheet(STYLE)
    app.setFont(QFont(UI_FONT, 11))

    # ① 先出启动页：后续所有耗时都发生在这张图底下
    splash = _make_splash(app)

    try:
        window = MainWindow()          # ② 构建主窗（不显示）
    except Exception:
        if splash is not None:
            splash.close()
        raise

    # ③ 隐藏状态下先渲染一遍：39 张分件解码、布局都在这里做完，
    #    这样主窗真正 show 的时候是「已经有画面」的，不会闪白
    window.grab()

    def _reveal() -> None:
        """④ 直接以最大化状态出现，然后撤掉启动页。"""
        screen = app.primaryScreen()
        if screen is not None:
            window.setGeometry(screen.availableGeometry())   # 先铺满，避免出现「小窗再跳大」
        window.setWindowState(Qt.WindowMaximized)
        window.show()
        if splash is not None:
            splash.raise_()
        _SplashCloser(splash, window)

    QTimer.singleShot(0, _reveal)

    if "--demo" in sys.argv:
        QTimer.singleShot(1500, window._speak)

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()


