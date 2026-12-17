# -*- coding: utf-8 -*-
"""入地电流计算页面：站内单相接地 I_G（I_n → I_g → I_G）。

界面分三块：
- 左：参数（电压等级、三相 / 单相短路电流、系统接线、变压器接线与参数）
- 右：结果（I_n 大字 + 中间量 + 自洽性提示）
- 下：预览（系统示意图 / 正序等效 / 零序等效——本版先占位）

口径：GB/T 50065-2011 附录 B 把 I_n 当已知输入，规范没给分配公式；
本页用零序分流模型 I_n = I_k1·Z0/Z_T0，见 grounding_calc/grounding/inflow.py。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import List, Optional

from PyQt5.QtCore import QTimer, Qt, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


def _pkg_dir() -> Path:
    here = Path(__file__).resolve().parent
    roots = [Path(getattr(sys, "_MEIPASS", here)), here, here.parent]
    for root in roots:
        cand = root / "grounding_calc"
        if (cand / "grounding" / "__init__.py").is_file():
            return cand
    return here / "grounding_calc"


_PKG_DIR = _pkg_dir()
if str(_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(_PKG_DIR))

try:
    from grounding import (LAYOUTS, VOLTAGE_LEVELS, WIRINGS, Transformer, compute,
                      ground_current, TripleTransformer, solve_system_impedance,
                      solve_auto, inflow_currents, inflow_currents_all,
                      avg_voltage, set_main_taps, TAP_KV,
                      solve_positive, solve_zero_network, trafo_branches,
                      solve_positive_auto)
    _IMPORT_ERROR = ""
except Exception as exc:                      # pragma: no cover
    LAYOUTS = (("double_source", "双电源"),)
    VOLTAGE_LEVELS = (110.0, 220.0)
    WIRINGS = (("YNd11", "双绕组 YNd11", True, "uk"),)
    Transformer = None
    compute = None
    TripleTransformer = None
    solve_system_impedance = None
    solve_auto = None
    inflow_currents = None
    inflow_currents_all = None
    avg_voltage = lambda v: v
    set_main_taps = lambda *a, **k: None
    TAP_KV = {}
    solve_positive = None
    solve_zero_network = None
    trafo_branches = None
    solve_positive_auto = None
    _IMPORT_ERROR = str(exc)

from grounding_preview import SystemDiagram  # noqa: E402
from grounding_seq import SequenceDiagram  # noqa: E402
from ui_widgets import SelectAllDoubleSpin, SelectAllSpin  # noqa: E402


class _NoWheelDoubleSpin(SelectAllDoubleSpin):
    """输入框不响应鼠标滚轮，避免滚动页面时误改数值。"""

    def wheelEvent(self, event):                # noqa: N802 (Qt 命名)
        event.ignore()


_STYLE = """
QWidget#groundingPage { background: #F0F8F7; }
QWidget#groundingPage QLabel#panelTitle {
    color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 14pt; font-weight: 600; }
QWidget#groundingPage QLabel#panelSub {
    color: #6F8F8C; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QWidget#groundingPage QPushButton#backBtn {
    background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 9px;
    color: #477C79; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QWidget#groundingPage QPushButton#backBtn:hover {
    background: #F1F9F8; border-color: #7FC9C5; color: #1B3A38; }
QWidget#groundingPage QPushButton#backBtn:pressed { background: #E3F4F2; }
QWidget#groundingPage QPushButton#gTool {
    background: #FFFFFF; border: 1px solid #BFDCD9; border-radius: 9px;
    color: #006E6B; font-family: "Microsoft YaHei UI"; font-size: 10pt;
    padding: 6px 16px; }
QWidget#groundingPage QPushButton#gTool:hover { background: #EAF7F5; }
QWidget#groundingPage QPushButton#gTool:pressed { background: #DCEEEC; }
QWidget#groundingPage QFrame#gCard {
    background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 12px; }
QWidget#groundingPage QScrollArea#gParamScroll,
QWidget#groundingPage QScrollArea#gResultScroll {
    background: transparent; border: none; }
QWidget#groundingPage QScrollBar:vertical {
    width: 10px; background: transparent; margin: 0; }
QWidget#groundingPage QScrollBar::handle:vertical {
    background: #CBD9D7; border-radius: 5px; min-height: 28px; }
QWidget#groundingPage QScrollBar::handle:vertical:hover { background: #A9C6C3; }
QWidget#groundingPage QScrollBar::add-line:vertical,
QWidget#groundingPage QScrollBar::sub-line:vertical { height: 0; }
QWidget#groundingPage QScrollBar::add-page:vertical,
QWidget#groundingPage QScrollBar::sub-page:vertical { background: transparent; }
QWidget#groundingPage QLabel#gField {
    color: #477C79; font-family: "Microsoft YaHei UI"; font-size: 9.5pt; }
QWidget#groundingPage QLabel#gSection {
    color: #006E6B; font-family: "Microsoft YaHei UI"; font-size: 10.5pt; font-weight: 600; }
QWidget#groundingPage QComboBox, QWidget#groundingPage QSpinBox,
QWidget#groundingPage QDoubleSpinBox {
    background: #FFFFFF; border: 1px solid #D3E7E5; border-radius: 8px;
    color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 10pt;
    padding: 4px 6px; min-height: 20px;
    selection-background-color: #BEE6E3; selection-color: #1B3A38; }
QWidget#groundingPage QComboBox:focus, QWidget#groundingPage QSpinBox:focus,
QWidget#groundingPage QDoubleSpinBox:focus { border-color: #7FC9C5; }
QWidget#groundingPage QComboBox QAbstractItemView {
    background: #FFFFFF; border: 1px solid #D3E7E5;
    selection-background-color: #E5F4F2; selection-color: #1B3A38; }
QWidget#groundingPage QLabel#gBig {
    color: #006E6B; font-family: "Microsoft YaHei UI"; font-size: 30pt; font-weight: 700; }
QWidget#groundingPage QLabel#gBigUnit {
    color: #6F8F8C; font-family: "Microsoft YaHei UI"; font-size: 12pt; }
QWidget#groundingPage QLabel#gFormula {
    color: #8FAFAC; font-family: "Microsoft YaHei UI"; font-size: 9.5pt; }
QWidget#groundingPage QLabel#gKey {
    color: #6F8F8C; font-family: "Microsoft YaHei UI"; font-size: 9.5pt; }
QWidget#groundingPage QLabel#gVal {
    color: #1B3A38; font-family: "Microsoft YaHei UI"; font-size: 10.5pt; font-weight: 600; }
QWidget#groundingPage QLabel#gWarn {
    color: #A8563C; font-family: "Microsoft YaHei UI"; font-size: 9.5pt; }
QWidget#groundingPage QLabel#gNote {
    color: #8FAFAC; font-family: "Microsoft YaHei UI"; font-size: 9pt; }
QWidget#groundingPage QLabel#gCalcHint {
    color: #2F6E52; background: #E6F4EC; border: 1px solid #BEDDCB;
    border-radius: 8px; padding: 6px 14px;
    font-family: "Microsoft YaHei UI"; font-size: 12pt; font-weight: 600; }
QWidget#groundingPage QLabel#gExportHint {
    color: #2F6E52; background: #F1F8F4; border: 1px solid #D3E7E5;
    border-radius: 6px; padding: 3px 10px;
    font-family: "Microsoft YaHei UI"; font-size: 9.5pt; }
QWidget#groundingPage QLabel#gChip {
    color: #2F6E52; background: #E6F4EC; border: 1px solid #BEDDCB;
    border-radius: 7px; padding: 3px 10px;
    font-family: "Microsoft YaHei UI"; font-size: 9pt; }
QWidget#groundingPage QLabel#gBanner {
    background: #FBEDE7; color: #A8563C; border: 1px solid #EFC8B8;
    border-radius: 8px; padding: 6px 12px; font-family: "Microsoft YaHei UI";
    font-size: 10pt; font-weight: 600; }
QWidget#groundingPage QLabel#gBannerOk {
    background: #E6F4EC; color: #2F6E52; border: 1px solid #BEDDCB;
    border-radius: 8px; padding: 6px 12px; font-family: "Microsoft YaHei UI";
    font-size: 10pt; font-weight: 600; }
QWidget#groundingPage QLabel#gChipWarn {
    color: #A8563C; background: #FBEDE7; border: 1px solid #EFC8B8;
    border-radius: 7px; padding: 3px 10px;
    font-family: "Microsoft YaHei UI"; font-size: 9pt; }
QWidget#groundingPage QTabWidget::pane {
    border: 1px solid #D3E7E5; border-radius: 10px; background: #FFFFFF; top: -1px; }
QWidget#groundingPage QTabBar::tab {
    background: #FFFFFF; border: 1px solid #D3E7E5; border-bottom: none;
    border-top-left-radius: 8px; border-top-right-radius: 8px;
    color: #477C79; font-family: "Microsoft YaHei UI"; font-size: 9.5pt;
    min-height: 30px; padding: 0px 16px; margin-right: 4px; }
QWidget#groundingPage QTabBar::tab:selected {
    background: #E5F4F2; color: #1B3A38; font-weight: 600; }
QWidget#groundingPage QLabel#gPlaceholder {
    color: #B4CFCC; font-family: "Microsoft YaHei UI"; font-size: 10pt; }
"""

#: 结果区细项（一次建好，之后只改数值）；标签用符号，单位放在值里，窄窗也不挤
_FORMULA_HTML = ("I<sub>G</sub> = D<sub>f</sub>·max[(I<sub>max</sub> − I<sub>n</sub>)·S<sub>f1</sub>, "
                 "I<sub>n</sub>·S<sub>f2</sub>]，D<sub>f</sub> = 1")

_NEXT_STEP_HTML = "下一步：用 I<sub>G</sub> 做接地电阻、跨步/接触电压校核"

#: 两电压等级（每行 4 项）
_DETAIL_TWO = (
    ("u_ph", "U<sub>ph</sub>"),
    ("ratio", "Z<sub>0</sub>/Z<sub>1</sub>"),
    ("i0", "I<sub>0</sub>"),
    ("rest", "I<sub>max</sub> − I<sub>n</sub>"),
    ("share", "I<sub>n</sub> / I<sub>k1</sub>"),
    ("ik3_pu", "I<sub>k3</sub><sup>*</sup>"),
    ("ik1_pu", "I<sub>k1</sub><sup>*</sup>"),
    ("x1_pu", "X<sub>s1</sub><sup>*</sup>"),
    ("x0_pu", "X<sup>(0)*</sup>"),
    ("xt0_pu", "X<sub>T</sub><sup>*</sup>"),
    ("xs0_pu", "X<sub>0</sub><sup>*</sup>"),
    ("ib", "I<sub>B</sub>"),
    ("ig_in", "I<sub>g</sub>(站内)"),
    ("ig_out", "I<sub>g</sub>(站外)"),
    ("ig", "I<sub>g</sub>（取大）"),
    ("iground", "I<sub>G</sub>"),
)

#: 三电压等级（新三绕组模型：正序 X1/X2/X3 + 零序 X4/X5/X6）
_DETAIL_THREE = (
    ("x1", "X<sub>1</sub>(750系统)"),
    ("x2", "X<sub>2</sub>(联络)"),
    ("x3", "X<sub>3</sub>(330系统)"),
    ("x5", "X<sub>5</sub>(联络零序)"),
    ("x4", "X<sub>4</sub>(750零序)"),
    ("x6", "X<sub>6</sub>(330零序)"),
    ("i_n_hv", "I<sub>n</sub>(高压侧)"),
    ("i_n_mv", "I<sub>n</sub>(中压侧)"),
    ("i_z", "I<sub>z</sub>"),
    ("iground3", "I<sub>G</sub>"),
    ("side3", "故障侧"),
    ("rel3", "拟合残差"),
)

_DETAIL_ROWS = _DETAIL_TWO + _DETAIL_THREE

#: 主分接默认电压（各电压等级，用户确认的一套）
_TAP_DEFAULT = {
    750.0: 765.0, 500.0: 525.0, 330.0: 345.0, 220.0: 230.0,
    110.0: 110.0, 66.0: 63.0, 35.0: 37.0, 10.0: 10.5,
}

#: 下拉框里的短标签（完整说明放 ToolTip，避免挤成省略号）
_WIRING_SHORT = {
    "YNd11": "YNd11（双绕组）",
    "Yd11": "Yd11（不接地）",
    "YNy0d11": "YNy0d11（三圈变）",
    "YNin0d11": "YNin0d11（自耦变）",
    "YNyn0d11": "YNyn0d11（三绕组）",
    "YNa0d11": "YNa0d11（自耦）",
    "YNd1": "YNd1（双绕组）",
}
_WIRING_DESC = {key: label for key, label, _g, _h in WIRINGS}

#: 电压等级组合（主人给的清单）：(等级个数, "高-中-低")
_VOLTAGE_SETS = (
    (3, "750-330-66"),
    (3, "500-220-66"),
    (3, "500-220-35"),
    (3, "330-110-35"),
    (3, "220-110-35"),
    (3, "220-110-10"),
    (3, "110-35-10"),
    (2, "110-35"),
    (2, "110-10"),
    (2, "330-35"),
    (2, "35-10"),
)

#: 接法随电压等级个数走
_WIRINGS_BY_COUNT = {
    2: ("YNd11", "Yd11"),
    3: ("YNy0d11", "YNin0d11"),
}

#: 组合下拉的显示顺序，按首级（最高侧）电压：110 → 330 → 750 → 220；
#: 没列到的（如 500）垫底。组内保持 _VOLTAGE_SETS 里的原顺序。
_LEVEL_ORDER = {"110": 0, "330": 1, "750": 2, "220": 3}

#: 双电压等级（只有高压 + 低压）的接地方式与可用接法，抄自主人填的
#: 《接地方式映射》：≥110 kV 有效接地、≤66 kV 非有效接地；110 kV 侧必有中性点，
#: 所以 110-35 / 110-10 只有 YNd11（Yd11 标了「没有这种情况」）。
#: "fault" 是能按 4.2.1-1 算 I_n 的故障级（只有有效接地的级别）。
_SET_INFO_TWO = {
    "110-35": {"modes": ("有效接地", "非有效接地"), "wirings": ("YNd11",), "fault": (110.0,)},
    "110-10": {"modes": ("有效接地", "非有效接地"), "wirings": ("YNd11",), "fault": (110.0,)},
    "330-35": {"modes": ("有效接地", "非有效接地"), "wirings": ("YNd11",), "fault": (330.0,)},
    "35-10": {"modes": ("非有效接地", "非有效接地"), "wirings": ("YNd11", "Yd11"), "fault": ()},
}


def _ordered_sets(n: int):
    items = [(i, combo) for i, (count, combo) in enumerate(_VOLTAGE_SETS) if count == n]
    items.sort(key=lambda t: (_LEVEL_ORDER.get(t[1].split("-")[0], 99), t[0]))
    return [combo for _, combo in items]


class GroundingPage(QWidget):
    closed = pyqtSignal()
    spoke = pyqtSignal(str)
    working = pyqtSignal()
    computed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("groundingPage")
        self.setStyleSheet(_STYLE)
        self._result = None
        self._detail: dict = {}
        self._three_mode = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._recompute)
        self._build()
        self._update_three_visibility()
        self._recompute()

    # ------------------------------------------------------------------
    # 拖拽尺寸
    # ------------------------------------------------------------------
    def minimumSizeHint(self):                # noqa: N802 (Qt 命名)
        from PyQt5.QtCore import QSize
        return QSize(780, 580)

    # ------------------------------------------------------------------
    # 布局
    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 8, 20, 12)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel("入地电流计算 · I<sub>G</sub>")
        title.setTextFormat(Qt.RichText)
        title.setObjectName("panelTitle")
        sub = QLabel("站内单相接地 · GB/T 50065-2011 附录 B")
        sub.setObjectName("panelSub")
        sub.setContentsMargins(0, 7, 0, 0)
        self.export_btn = QPushButton("导出计算书")
        self.export_btn.setObjectName("gTool")
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.clicked.connect(self._export_book)
        self.export_ground_btn = QPushButton("导出到接地设计")
        self.export_ground_btn.setObjectName("gTool")
        self.export_ground_btn.setCursor(Qt.PointingHandCursor)
        self.export_ground_btn.setToolTip("把当前算出的 I_G 保存下来，供接地设计模块导入")
        self.export_ground_btn.clicked.connect(self._export_to_grounding_design)
        self.auto_chk = QCheckBox("自动计算")
        self.auto_chk.setChecked(True)
        self.auto_chk.setToolTip("勾选：改参数自动重算；取消：改完参数点「计算」")
        self.auto_chk.stateChanged.connect(self._on_auto_changed)
        self.calc_btn = QPushButton("计算")
        self.calc_btn.setObjectName("gTool")
        self.calc_btn.setCursor(Qt.PointingHandCursor)
        self.calc_btn.setToolTip("按当前输入重新计算")
        self.calc_btn.clicked.connect(self._recompute_now)
        back = QPushButton("退出")
        back.setObjectName("backBtn")
        back.setFixedSize(86, 32)
        back.setCursor(Qt.PointingHandCursor)
        back.clicked.connect(self.closed.emit)
        head.addWidget(title)
        head.addWidget(sub)
        head.addStretch(1)
        head.addWidget(self.auto_chk)
        head.addWidget(self.calc_btn)
        head.addWidget(self.export_btn)
        head.addWidget(self.export_ground_btn)
        head.addWidget(back)
        root.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_params(), 0)
        body.addWidget(self._build_result(), 1)
        root.addLayout(body, 3)
        root.addWidget(self._build_preview(), 2)
        self._update_mode_hint()

    # ------------------------------------------------------------------
    # 左：参数
    # ------------------------------------------------------------------
    def _build_params(self) -> QWidget:
        card = QFrame()
        card.setObjectName("gCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(5)

        lay.addWidget(self._section("电压等级"))
        self.count_combo = QComboBox()
        self.count_combo.addItem("三个电压等级", 3)
        self.count_combo.addItem("两个电压等级", 2)
        self.count_combo.setCurrentIndex(self.count_combo.findData(2))
        lay.addLayout(self._row("电压等级个数", self.count_combo))

        self.set_combo = QComboBox()
        lay.addLayout(self._row("电压等级组合", self.set_combo))

        self.ik3 = self._spin(0.1, 200.0, 25.0, " kA", 3)
        self.ik1 = self._spin(0.1, 200.0, 20.0, " kA", 3)
        self.ik1.setToolTip(
            "该接线下的单相接地实测电流。\n"
            "改台数时要一起改，否则反推的系统零序会跟着变。"
        )
        self.tap_h = self._spin(1.0, 2000.0, 115.0, " kV", 1)
        self.tap_m = self._spin(1.0, 2000.0, 115.0, " kV", 1)
        self.tap_l = self._spin(1.0, 2000.0, 10.5, " kV", 1)
        self.tap_m_row = QWidget()
        _tm = QVBoxLayout(self.tap_m_row)
        _tm.setContentsMargins(0, 0, 0, 0)
        _tm.setSpacing(5)
        _tm.addLayout(self._row("中压侧主分接", self.tap_m))
        _tm.addLayout(self._row("低压侧主分接", self.tap_l))
        lay.addLayout(self._row("高压侧主分接", self.tap_h))
        lay.addWidget(self.tap_m_row)
        lay.addLayout(self._row("高压侧三相短路", self.ik3))
        lay.addLayout(self._row("高压侧单相短路", self.ik1))
        self.ik3m = self._spin(0.1, 200.0, 40.0, " kA", 3)
        self.ik1m = self._spin(0.1, 200.0, 25.0, " kA", 3)
        self.ik3m.setToolTip("中压侧母线三相短路电流")
        self.ik1m.setToolTip("中压侧母线单相接地电流")
        self.mid_curr_box = QWidget()
        _mb = QVBoxLayout(self.mid_curr_box)
        _mb.setContentsMargins(0, 0, 0, 0)
        _mb.setSpacing(5)
        _mb.addLayout(self._row("中压侧三相短路", self.ik3m))
        _mb.addLayout(self._row("中压侧单相短路", self.ik1m))
        lay.addWidget(self.mid_curr_box)
        self.ik3l = self._spin(0.1, 200.0, 40.0, " kA", 3)
        self.ik3l.setToolTip("低压侧（第三绕组）母线三相短路电流")
        self.low_curr_row = QWidget()
        _lc = QVBoxLayout(self.low_curr_row)
        _lc.setContentsMargins(0, 0, 0, 0)
        _lc.addLayout(self._row("低压侧三相短路", self.ik3l))
        lay.addWidget(self.low_curr_row)

        lay.addSpacing(4)
        lay.addWidget(self._section("主变"))

        self.count = SelectAllSpin()
        self.count.setRange(1, 8)
        self.count.setValue(2)
        self.count.setToolTip(
            "同型主变并联台数。\n"
            "改台数时记得同步改单相接地电流 I_k1。"
        )
        lay.addLayout(self._row("变压器台数", self.count))


        self.capacity = self._spin(1.0, 5000.0, 50.0, " MVA", 0)
        self.capacity.setToolTip("单台额定容量")
        lay.addLayout(self._row("单台容量", self.capacity))

        # 两级：一个 Uk；三级：三个 Uk（高-中、高-低、中-低）
        self.uk = self._spin(0.0, 40.0, 8.5, " %", 2)
        self.uk.setToolTip("短路阻抗 Uk%；双绕组 YNd 的零序阻抗取此值")
        self.uk_row = QWidget()
        _uk_lay = QHBoxLayout(self.uk_row)
        _uk_lay.setContentsMargins(0, 0, 0, 0)
        _uk_lay.addLayout(self._row("Uk%（双绕组）", self.uk))
        lay.addWidget(self.uk_row)

        self.three_panel = QWidget()
        tp = QVBoxLayout(self.three_panel)
        tp.setContentsMargins(0, 0, 0, 0)
        tp.setSpacing(5)
        self.uk_hm = self._spin(0.0, 60.0, 14.0, " %", 2)
        self.uk_hl = self._spin(0.0, 60.0, 23.0, " %", 2)
        self.uk_ml = self._spin(0.0, 60.0, 8.0, " %", 2)
        for w, tip in ((self.uk_hm, "三绕组 Uk 高-中"), (self.uk_hl, "三绕组 Uk 高-低"),
                       (self.uk_ml, "三绕组 Uk 中-低")):
            w.setToolTip(tip)
        tp.addLayout(self._pair("Uk 高-中 / 高-低", self.uk_hm, self.uk_hl))
        tp.addLayout(self._row("Uk 中-低", self.uk_ml))
        lay.addWidget(self.three_panel)

        self.rn = self._spin(0.0, 100.0, 0.0, " Ω", 2)
        self.rn.setToolTip("中性点经小电阻接地时填 R_n，直接接地填 0")
        self.zmanual = self._spin(0.0, 2000.0, 0.0, " Ω", 3)
        self.zmanual.setToolTip("填 0 表示按 Uk% 估算；三绕组 / 自耦变建议填厂家零序参数")
        # 中性点小电阻 / 手填零序阻抗暂时不开放（先隐藏，内核字段保留）

        lay.addSpacing(4)
        lay.addWidget(self._section("入地电流"))
        self.sf1 = self._spin(0.0, 1.0, 0.5, "", 2)
        self.sf1.setToolTip(
            "站内分流系数 S_f1（附录 B.0.1-1）：I_g = (I_max − I_n)·S_f1。\n"
            "未计站外系统时取偏保守值。"
        )
        self.sf2 = self._spin(0.0, 1.0, 0.9, "", 2)
        self.sf2.setToolTip(
            "站外分流系数 S_f2（附录 B.0.1-2）：站外故障时 I_g = I_n·S_f2。"
        )
        lay.addLayout(self._pair("S<sub>f1</sub> / S<sub>f2</sub>", self.sf1, self.sf2))


        lay.addStretch(1)
        self.msg = QLabel("")
        self.msg.setObjectName("gNote")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)

        self.tap_h.valueChanged.connect(self._queue)
        self.tap_m.valueChanged.connect(self._queue)
        self.tap_l.valueChanged.connect(self._queue)
        self.count_combo.currentIndexChanged.connect(self._on_count_changed)
        self.set_combo.currentIndexChanged.connect(self._on_set_changed)
        for w in (self.ik3, self.ik1, self.ik3m, self.ik1m, self.ik3l,
                  self.tap_h, self.tap_m, self.tap_l, self.capacity, self.uk,
                  self.uk_hm, self.uk_hl, self.uk_ml, self.rn, self.zmanual,
                  self.sf1, self.sf2):
            w.valueChanged.connect(self._queue)
        self.count.valueChanged.connect(self._queue)

        for combo in (self.count_combo, self.set_combo):
            self._style_combo(combo)

        self._fill_sets("110-10")
        self._fill_taps()

        # 窗口压到最小高度时参数区要能滚，不然最下面几行被裁掉
        scroll = QScrollArea()
        scroll.setObjectName("gParamScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setFixedWidth(384)
        scroll.setWidget(card)
        return scroll

    def _build_result(self) -> QWidget:
        card = QFrame()
        card.setObjectName("gCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 12)
        lay.setSpacing(8)

        cap = QLabel("站内单相接地时，流经本站设备中性点的故障电流")
        cap.setObjectName("panelSub")
        lay.addWidget(cap)

        self.mode_hint = QLabel("")
        self.mode_hint.setObjectName("gNote")
        self.mode_hint.setWordWrap(True)
        lay.addWidget(self.mode_hint)

        big_row = QHBoxLayout()
        big_row.setSpacing(8)
        self.big = QLabel("—")
        self.big.setObjectName("gBig")
        self.unit = QLabel("kA")
        self.unit.setObjectName("gBigUnit")
        self.unit.setContentsMargins(0, 14, 0, 0)
        self.chip = QLabel("")
        self.chip.setObjectName("gChip")
        self.chip.setAlignment(Qt.AlignCenter)
        big_row.addWidget(self.big)
        big_row.addWidget(self.unit)
        big_row.addSpacing(12)
        big_row.addWidget(self.chip, 0, Qt.AlignBottom)
        big_row.addStretch(1)
        self.calc_hint = QLabel("")
        self.calc_hint.setObjectName("gCalcHint")
        self.calc_hint.setAlignment(Qt.AlignRight | Qt.AlignBottom)
        self.calc_hint.setContentsMargins(0, 0, 0, 6)
        self.export_hint = QLabel("")
        self.export_hint.setObjectName("gExportHint")
        self.export_hint.setAlignment(Qt.AlignRight)
        self.export_hint.setWordWrap(True)
        right_col = QVBoxLayout()
        right_col.setSpacing(4)
        right_col.addWidget(self.calc_hint, 0, Qt.AlignRight)
        right_col.addWidget(self.export_hint, 0, Qt.AlignRight)
        big_row.addLayout(right_col)
        lay.addLayout(big_row)

        # 中压侧有无源、非常规口径时的醒目提示条
        self.banner = QLabel("")
        self.banner.setObjectName("gBannerOk")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        lay.addWidget(self.banner)

        self.formula = QLabel(_FORMULA_HTML)
        self.formula.setTextFormat(Qt.RichText)
        self.formula.setObjectName("gFormula")
        lay.addWidget(self.formula)

        self.level_hint = QLabel("")
        self.level_hint.setObjectName("gNote")
        self.level_hint.setWordWrap(True)
        lay.addWidget(self.level_hint)

        def _build_grid(rows) -> QWidget:
            box = QWidget()
            g = QGridLayout(box)
            g.setContentsMargins(0, 0, 0, 0)
            g.setHorizontalSpacing(10)
            g.setVerticalSpacing(6)
            for i, (key, label) in enumerate(rows):
                r, c = divmod(i, 4)
                k = QLabel(label)
                k.setObjectName("gKey")
                k.setTextFormat(Qt.RichText)
                v = QLabel("—")
                v.setObjectName("gVal")
                g.addWidget(k, r, c * 2)
                g.addWidget(v, r, c * 2 + 1)
                self._detail[key] = v
            for col in range(4):
                g.setColumnStretch(col * 2 + 1, 1)
            return box

        self.two_grid = _build_grid(_DETAIL_TWO)
        self.three_grid = _build_grid(_DETAIL_THREE)
        lay.addWidget(self.two_grid)
        lay.addWidget(self.three_grid)
        self.three_grid.setVisible(False)

        self.warn = QLabel("")
        self.warn.setObjectName("gWarn")
        self.warn.setWordWrap(True)
        lay.addWidget(self.warn)

        self.note = QLabel("")
        self.note.setObjectName("gNote")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)

        lay.addStretch(1)
        self.next_step = QLabel(_NEXT_STEP_HTML)
        self.next_step.setTextFormat(Qt.RichText)
        self.next_step.setObjectName("gFormula")
        self.next_step.setWordWrap(True)
        lay.addWidget(self.next_step)

        # 窗口压到最小高度时，结果区也要能滚，不然几行字会叠在一起
        scroll = QScrollArea()
        scroll.setObjectName("gResultScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setWidget(card)
        return scroll

    # ------------------------------------------------------------------
    # 下：预览（系统简图已接，两张等效图待画）
    # ------------------------------------------------------------------
    def _build_preview(self) -> QWidget:
        self.preview = QTabWidget()
        self.preview.setObjectName("gPreview")
        self.preview.setMinimumHeight(190)
        self.preview.tabBar().setMinimumHeight(38)
        self.system_diagram = SystemDiagram()
        self.preview.addTab(self.system_diagram, "系统简图")
        self.pos_diagram = SequenceDiagram("positive")
        self.preview.addTab(self.pos_diagram, "正序等效图")
        self.zero_diagram = SequenceDiagram("zero")
        self.preview.addTab(self.zero_diagram, "零序等效图")
        return self.preview

    # ------------------------------------------------------------------
    # 小工具
    # ------------------------------------------------------------------
    def _section(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("gSection")
        return lab

    def _row(self, label: str, widget: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        lab = QLabel(label)
        lab.setObjectName("gField")
        lab.setTextFormat(Qt.RichText)
        lab.setFixedWidth(132)
        row.addWidget(lab)
        row.addWidget(widget, 1)
        return row

    def _pair(self, label: str, left: QWidget, right: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(6)
        lab = QLabel(label)
        lab.setObjectName("gField")
        lab.setTextFormat(Qt.RichText)
        lab.setFixedWidth(132)
        row.addWidget(lab)
        row.addWidget(left, 1)
        row.addWidget(right, 1)
        return row

    def _spin(self, lo: float, hi: float, val: float, suffix: str, dec: int) -> QDoubleSpinBox:
        s = _NoWheelDoubleSpin()
        s.setRange(lo, hi)
        s.setDecimals(dec)
        s.setSingleStep(1.0 if dec == 0 else 0.1)
        s.setSuffix(suffix)
        s.setValue(val)
        return s

    def _queue(self, *_args) -> None:
        if hasattr(self, "auto_chk") and not self.auto_chk.isChecked():
            self.msg.setText("参数已修改，点「计算」更新。")
            if hasattr(self, "calc_hint"):
                self.calc_hint.setText("参数已改，待计算")
            return
        self._timer.start()

    def _on_auto_changed(self, *_args) -> None:
        if self.auto_chk.isChecked():
            self._queue()

    def _recompute_now(self) -> None:
        """点「计算」按钮：立即重算（不管自动计算开关）。"""
        self._timer.stop()
        self._recompute()

    def _busy(self, on: bool) -> None:
        if on:
            if hasattr(self, "calc_hint"):
                self.calc_hint.setText("计算中…")
            if hasattr(self, "export_hint"):
                self.export_hint.setText("")
            self.msg.setText("计算中…")
            QApplication.processEvents()
        elif hasattr(self, "calc_hint"):
            t = self.msg.text()
            self.calc_hint.setText("已算 ✓" if (t.startswith("已算") or t.startswith("不计算")) else "")


    # ------------------------------------------------------------------
    # 级联：电压等级个数 → 组合 → 故障点电压等级；台数 → 接法
    # ------------------------------------------------------------------
    def _style_combo(self, combo: QComboBox) -> None:
        """下拉弹出列表是独立顶层窗口，页面样式表管不到它，必须单独设。"""
        view = combo.view()
        view.setStyleSheet(
            "QAbstractItemView { background: #FFFFFF; color: #1B3A38;"
            " border: 1px solid #D3E7E5;"
            " selection-background-color: #E5F4F2; selection-color: #1B3A38;"
            " outline: none; }"
        )

    def _fill_sets(self, default: str = "") -> None:
        n = int(self.count_combo.currentData() or 3)
        self.set_combo.blockSignals(True)
        self.set_combo.clear()
        for combo in _ordered_sets(n):
            self.set_combo.addItem(combo.replace("-", " / ") + " kV", combo)
        self.set_combo.blockSignals(False)
        if not default and n == 3:
            default = "330-110-35"
        idx = self.set_combo.findData(default) if default else 0
        self.set_combo.setCurrentIndex(max(idx, 0))
        self._apply_sample_defaults(self.set_combo.currentData())
        self.wiring_key = self._auto_wiring(n)
        self._update_mode_hint()

    #: 切换电压等级时套用的示例数据（330-110-35 主算例）
    _SAMPLES = {
        "110-35-10": dict(ik3=10.08, ik1=9.86, count=3, capacity=50.0,
                           uk_hm=10.5, uk_hl=18.0, uk_ml=6.5),
        "750-330-66": dict(ik3=43.001, ik1=40.014, ik3m=51.961, ik1m=59.524,
                           ik3l=44.576, count=2, capacity=2100.0,
                           uk_hm=18.0, uk_hl=56.0, uk_ml=36.0),
        "330-110-35": dict(ik3=17.1716, ik1=15.4151, ik3m=32.9896, ik1m=36.9733,
                           ik3l=25.5773, count=2, capacity=180.0,
                           uk_hm=14.0, uk_hl=23.0, uk_ml=8.0),
    }

    def _apply_sample_defaults(self, combo) -> None:
        s = self._SAMPLES.get(str(combo or ""))
        if not s:
            return
        for widget, key in ((self.ik3, "ik3"), (self.ik1, "ik1"),
                            (self.ik3m, "ik3m"), (self.ik1m, "ik1m"),
                            (self.count, "count"), (self.capacity, "capacity"),
                            (self.uk_hm, "uk_hm"), (self.uk_hl, "uk_hl"),
                            (self.uk_ml, "uk_ml"), (self.ik3l, "ik3l")):
            if key in s:
                widget.setValue(s[key])

    def _auto_wiring(self, n: int) -> str:
        """两级 → YNd11；三级按高压侧：≥330 自耦变，220/110 三圈变。"""
        if n == 2:
            return "YNd11"
        combo = str(self.set_combo.currentData() or "")
        lv = [float(v) for v in combo.split("-") if v]
        return "YNin0d11" if (lv and lv[0] >= 330) else "YNy0d11"

    def _usable_wirings(self, n: int, set_key: str):
        info = _SET_INFO_TWO.get(set_key) if n == 2 else None
        if info:
            return info["wirings"]
        return _WIRINGS_BY_COUNT[n]

    def _update_mode_hint(self) -> None:
        if not hasattr(self, "mode_hint"):
            return
        n = int(self.count_combo.currentData() or 3)
        key = self.set_combo.currentData() or ""
        levels = [v for v in str(key).split("-") if v]
        info = _SET_INFO_TWO.get(key) if n == 2 else None
        if info:
            names = ("高压", "低压")
            parts = ["%s %s kV：%s" % (names[i], v, info["modes"][i])
                     for i, v in enumerate(levels)]
            text = "分级接地方式：" + " ｜ ".join(parts)
            if not info["fault"]:
                text += "\n两级都不是有效接地系统 → 不按 4.2.1-1 的 I_n 算，改按 4.2.1-2（R≤120/I_g 且 ≤4Ω）"
            self.mode_hint.setText(text)
        else:
            names = ("高压", "中压", "低压")
            parts = []
            for i, v in enumerate(levels):
                mode = "有效接地" if float(v) >= 110.0 else "非有效接地"
                parts.append("%s %s kV：%s" % (names[i] if i < 3 else "第%d级" % (i + 1), v, mode))
            self.mode_hint.setText("分级接地方式：" + " ｜ ".join(parts))

    def _update_three_visibility(self) -> None:
        """三个电压等级时显示中压侧电流与三个 Uk。"""
        is3 = int(self.count_combo.currentData() or 3) == 3
        if hasattr(self, "three_panel"):
            self.three_panel.setVisible(is3)
        if hasattr(self, "uk_row"):
            self.uk_row.setVisible(not is3)
        if hasattr(self, "tap_m_row"):
            self.tap_m_row.setVisible(is3)
        if hasattr(self, "low_curr_row"):
            self.low_curr_row.setVisible(is3)
        if hasattr(self, "mid_curr_box"):
            combo = str(self.set_combo.currentData() or "")
            lv = [float(v) for v in combo.split("-") if v]
            mid_grounded = (lv[1] >= 110) if len(lv) > 1 else True
            self.mid_curr_box.setVisible(mid_grounded)
        # 中压侧电流在两种模式下都要用：I_k1,M 解零序，I_k3,M 作校验

    def _on_count_changed(self, *_args) -> None:
        self._fill_sets()
        self._update_three_visibility()
        self._queue()

    def _fill_taps(self) -> None:
        """主分接改成输入值：默认填平均额定电压。"""
        combo = str(self.set_combo.currentData() or "")
        lv = [float(v) for v in combo.split("-") if v]
        for widget, kv in ((self.tap_h, lv[0] if lv else 110.0),
                           (self.tap_m, lv[1] if len(lv) > 1 else 110.0),
                           (self.tap_l, lv[2] if len(lv) > 2 else 10.0)):
            widget.blockSignals(True)
            widget.setValue(_TAP_DEFAULT.get(float(kv), avg_voltage(kv)))
            widget.blockSignals(False)

    def _on_set_changed(self, *_args) -> None:
        n = int(self.count_combo.currentData() or 3)
        self.wiring_key = self._auto_wiring(n)
        self._apply_sample_defaults(self.set_combo.currentData())
        self._fill_taps()
        self._update_three_visibility()
        self._update_mode_hint()
        self._queue()

    # ------------------------------------------------------------------
    # 计算
    # ------------------------------------------------------------------
    def inputs(self):
        """当前界面上的输入（给测试与后续模块复用）。"""
        return dict(
            voltage_count=int(self.count_combo.currentData() or 3),
            voltage_set=self.set_combo.currentData() or "",
            ik3_ka=float(self.ik3.value()),
            ik1_ka=float(self.ik1.value()),
            count=int(self.count.value()),
            capacity_mva=float(self.capacity.value()),
            uk_percent=float(self.uk.value()),
            wiring=getattr(self, "wiring_key", "YNd11"),
            neutral_resistor_ohm=float(self.rn.value()),
            zero_ohm=(float(self.zmanual.value()) if self.zmanual.value() > 0 else None),
            sf1=float(self.sf1.value()),
            sf2=float(self.sf2.value()),
            ik3m_ka=float(self.ik3m.value()),
            ik1m_ka=float(self.ik1m.value()),
            uk_hm=float(self.uk_hm.value()),
            uk_hl=float(self.uk_hl.value()),
            uk_ml=float(self.uk_ml.value()),
            tap_h_kv=float(self.tap_h.value()),
            tap_m_kv=float(self.tap_m.value()),
            tap_l_kv=float(self.tap_l.value()),
            ik3l_ka=float(self.ik3l.value()),
        )

    def _fault_levels(self):
        """能按 4.2.1-1 算 I_n 的电压等级（只含有效接地的级）。"""
        n = int(self.count_combo.currentData() or 3)
        key = self.set_combo.currentData() or ""
        levels = tuple(float(v) for v in str(key).split("-") if v)
        info = _SET_INFO_TWO.get(key) if n == 2 else None
        if info:
            return info["fault"]
        if n == 3:
            # 三级组合的「各级接地方式」还没接表，先只按最高级出数，等主人定
            return levels[:1]
        return levels

    def _transformers(self, kw):
        return [Transformer(
            capacity_mva=kw["capacity_mva"],
            uk_percent=kw["uk_percent"],
            count=kw["count"],
            wiring=kw["wiring"],
            neutral_resistor_ohm=kw["neutral_resistor_ohm"],
            zero_ohm=kw["zero_ohm"],
        )]

    def _apply_taps(self, kw) -> None:
        """把主分接电压交给内核做基准。"""
        lv = [float(v) for v in str(kw.get("voltage_set") or "").split("-") if v]
        taps = {}
        if lv and kw.get("tap_h_kv"):
            taps[lv[0]] = kw["tap_h_kv"]
        if len(lv) > 1 and kw["voltage_count"] == 3 and kw.get("tap_m_kv"):
            taps[lv[1]] = kw["tap_m_kv"]
        if len(lv) > 2 and kw["voltage_count"] == 3 and kw.get("tap_l_kv"):
            taps[lv[2]] = kw["tap_l_kv"]
        set_main_taps(taps)

    def _recompute(self) -> None:
        self._busy(True)
        try:
            self._recompute_impl()
        finally:
            self._busy(False)

    def _recompute_impl(self) -> None:
        if compute is None or Transformer is None:
            self._show_error("计算内核未加载：" + _IMPORT_ERROR)
            return
        kw = self.inputs()
        self._apply_taps(kw)
        if kw["voltage_count"] == 3:
            self._recompute_three(kw)
            return
        levels = self._fault_levels()
        if not levels:
            # 仍画系统简图（参数有），等效图不适用
            if hasattr(self, "system_diagram"):
                self.system_diagram.set_model(self._diagram_model(kw, None))
            if hasattr(self, "pos_diagram"):
                self.pos_diagram.set_model(None)
                self.zero_diagram.set_model(None)
            self._show_rule()
            return

        results = []
        for v in levels:
            try:
                res = compute(v, kw["ik3_ka"], kw["ik1_ka"], self._transformers(kw))
            except ValueError as exc:
                self._set_diagrams(kw, None)
                self._show_error("（%g kV 级）%s" % (v, str(exc)))
                return
            results.append(res)
        best = max(results, key=lambda r: r.in_ka)
        self._result = best
        self._last_kw = kw
        self._results = results
        try:
            self._ground = ground_current(best, kw["sf1"], kw["sf2"])
        except ValueError as exc:
            self._set_diagrams(kw, best)
            self._show_error("（分流系数）%s" % exc)
            return
        self._show_result(best, results)
        self._set_diagrams(kw, best)

    def _recompute_three(self, kw) -> None:
        """三电压等级新模型：三侧三相反推 X1/X2/X3，零序 X5 步进解 X4/X6，取 I_G 最大。"""
        if solve_positive is None or solve_zero_network is None or TripleTransformer is None:
            self._show_error("三绕组内核未加载：" + _IMPORT_ERROR)
            return
        levels = tuple(float(v) for v in str(kw["voltage_set"]).split("-") if v)
        if len(levels) < 3:
            self._show_error("电压等级组合不完整，请重新选择。")
            return
        u_h, u_m, u_l = levels[0], levels[1], levels[2]
        if levels[1] < 110:
            # 中压非有效接地（如 110-35-10）：中低压都不接地，按老算法只算高压侧
            trafo = TripleTransformer(
                capacity_mva=kw["capacity_mva"],
                uk_hm=kw["uk_hm"], uk_hl=kw["uk_hl"], uk_ml=kw["uk_ml"],
                count=kw["count"], wiring=kw["wiring"],
            )
            try:
                si, mode = solve_auto(
                    kw["ik3_ka"], kw["ik1_ka"], 0.0, 0.0, u_h, u_m, trafo,
                    mid_zero_grounded=False)
                items = inflow_currents_all(si, u_h, u_m, kw["ik1_ka"], 0.0,
                                            kw["sf1"], kw["sf2"],
                                            u_l_kv=u_l, mid_grounded=False)
                infl = max(items, key=lambda x: x.ig_ground_ka)
            except Exception as exc:  # noqa: BLE001
                self._set_diagrams(kw, None)
                self._show_error(str(exc))
                return
            self._result = None
            self._last_kw = kw
            self._three = infl
            self._three_si = si
            self._three_mode = mode
            self._best3 = None
            self._ground = None
            if hasattr(self, "pos_diagram"):
                self.pos_diagram.set_model(dict(
                    x1h=si.x1_h, x_h=si.x_h, x_m=si.x_m, x1m=None,
                    ik3h=kw["ik3_ka"], ik3m=0.0, source=False))
                u_ph_h = avg_voltage(u_h) / 3 ** 0.5
                u_h0 = infl.ua0_kv / u_ph_h
                inner = 1.0 / (1.0 / si.x_l + 1.0 / (si.x_m + si.x0_m))
                u_n0 = u_h0 * inner / (si.x_h + inner)
                u_m0 = u_n0 * si.x0_m / (si.x_m + si.x0_m)
                self.zero_diagram.set_model(dict(
                    x0h=si.x0_h, x_h=si.x_h, x_l=si.x_l, x_m=si.x_m,
                    x0m=None, u_h0=u_h0, u_n0=u_n0, u_m0=u_m0,
                    i_hv0=(u_n0 - u_h0) / si.x_h,
                    i_mv0=(u_m0 - u_n0) / si.x_m,
                    i_l0=u_n0 / si.x_l,
                    i_sys_h0=u_h0 / si.x0_h,
                    i_sys_m0=0.0,
                    ik1h=kw["ik1_ka"], ik1m=0.0))
            self._show_three_old(kw, si, infl)
            return
        trafo = TripleTransformer(
            capacity_mva=kw["capacity_mva"],
            uk_hm=kw["uk_hm"], uk_hl=kw["uk_hl"], uk_ml=kw["uk_ml"],
            count=kw["count"], wiring=kw["wiring"],
        )
        try:
            branches = trafo_branches(trafo, u_h_kv=u_h)
            self._branches3 = branches
            pos = solve_positive_auto(kw["ik3_ka"], kw["ik3m_ka"], kw["ik3l_ka"],
                                      u_h, u_m, u_l, trafo)
            zero = solve_zero_network(
                kw["ik3_ka"], kw["ik1_ka"], kw["ik3m_ka"], kw["ik1m_ka"],
                kw["ik3l_ka"], u_h, u_m, u_l,
                pos["x1"], pos["x2"], pos["x3"], branches,
                sf1=kw["sf1"], sf2=kw["sf2"])
        except Exception as exc:  # noqa: BLE001
            self._set_diagrams(kw, None)
            self._show_error(str(exc))
            return
        best = zero.get("best")
        if best is None:
            self._set_diagrams(kw, None)
            self._show_error("零序反推失败：X5 步进范围内没有可解档")
            return
        self._result = None
        self._last_kw = kw
        self._pos = pos
        self._zero = zero
        self._best3 = best
        self._ground = None
        if hasattr(self, "system_diagram"):
            self.system_diagram.set_model(
                self._diagram_model(kw, None, None, in_g=best["ig"]))
        if hasattr(self, "pos_diagram"):
            model = dict(pns=True, branches=list(branches),
                         x1=pos["x1"], x2=pos["x2"], x3=pos["x3"],
                         x4=best["x4"], x5=best["x5"], x6=best["x6"],
                         mode=pos.get("mode", "有源"),
                         side=best.get("side", "M"), ig=best.get("ig"))
            self.pos_diagram.set_model(model)
            self.zero_diagram.set_model(model)
        self._show_three(kw, pos, zero, best)

    def _show_three_old(self, kw, si, infl) -> None:
        """中低压非有效（110-35-10）：老算法只算高压侧。"""
        shown = infl.ig_ground_ka
        self.big.setText("%.2f" % shown)
        self.unit.setVisible(True)
        self.formula.setText(
            "I<sub>G</sub> = D<sub>f</sub>·max[(I<sub>k1</sub> − I<sub>n</sub>)·S<sub>f1</sub>, "
            "I<sub>n</sub>·S<sub>f2</sub>]")
        self.formula.setTextFormat(Qt.RichText)
        self.chip.setObjectName("gChip")
        self.chip.setText("有效接地")
        self.chip.setStyleSheet("")
        self.chip.style().unpolish(self.chip)
        self.chip.style().polish(self.chip)
        self.chip.setVisible(True)
        for lab in self._detail.values():
            lab.setText("—")
        self.two_grid.setVisible(False)
        self.three_grid.setVisible(True)
        d = self._detail
        d["x1"].setText("%.6f" % si.x1_h)
        d["x2"].setText("—")
        d["x3"].setText("∞")
        d["x5"].setText("—")
        d["x4"].setText("%.6f" % si.x0_h)
        d["x6"].setText("∞")
        d["i_n_hv"].setText("%.4f kA" % infl.i_n_hv)
        d["i_n_mv"].setText("%.4f kA" % infl.i_n_mv)
        d["i_z"].setText("%.4f kA" % infl.i_z)
        d["iground3"].setText("%.4f kA" % shown)
        d["side3"].setText("高压侧")
        d["rel3"].setText("—")
        self.banner.setObjectName("gBannerOk")
        self.banner.setText("中低压均非有效接地：按老算法只算高压侧单相接地（X0M = ∞）")
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.banner.setVisible(True)
        self.warn.setText("！ 中低压均非有效接地，只算高压侧故障")
        self.note.setText("110-35-10 组合：中压 35、低压 10 均非有效接地，"
                          "零序网在中压侧断开，只算高压侧单相接地入地电流。")
        self.note.setTextFormat(Qt.RichText)
        if hasattr(self, "level_hint"):
            self.level_hint.setText("")
        self.next_step.setText(_NEXT_STEP_HTML)
        self.next_step.setTextFormat(Qt.RichText)
        self.msg.setText("已算：I_G = %.3f kA（高压侧）" % shown)

    def _show_three(self, kw, pos, zero, best) -> None:
        shown = best["ig"]
        self.big.setText("%.2f" % shown)
        self.unit.setVisible(True)
        self.formula.setText(
            "I<sub>G</sub> = D<sub>f</sub>·max[(I<sub>k1</sub> − I<sub>z</sub>)·S<sub>f1</sub>, "
            "I<sub>z</sub>·S<sub>f2</sub>]，I<sub>z</sub> = |I<sub>n,HV</sub> − I<sub>n,MV</sub>|")
        self.formula.setTextFormat(Qt.RichText)
        self.chip.setObjectName("gChip")
        self.chip.setText("有效接地")
        self.chip.setToolTip("三电压等级：新三绕组模型")
        self.chip.style().unpolish(self.chip)
        self.chip.style().polish(self.chip)
        self.chip.setVisible(True)
        for lab in self._detail.values():
            lab.setText("—")
        self.two_grid.setVisible(False)
        self.three_grid.setVisible(True)
        d = self._detail
        d["x1"].setText("%.6f" % pos["x1"])
        d["x2"].setText("%.6f" % pos["x2"])
        d["x3"].setText("%.6f" % pos["x3"])
        d["x5"].setText("%.5f" % best["x5"])
        d["x4"].setText("%.5f" % best["x4"])
        d["x6"].setText("%.5f" % best["x6"])
        d["i_n_hv"].setText("%.4f kA" % best["i_n_hv"])
        d["i_n_mv"].setText("%.4f kA" % best["i_n_mv"])
        d["i_z"].setText("%.4f kA" % best["i_z"])
        d["iground3"].setText("%.4f kA" % best["ig"])
        d["side3"].setText("750 kV 侧" if best["side"] == "H" else "330 kV 侧")
        d["rel3"].setText("%.2e" % best["rel"])
        if pos.get("mode") == "无源":
            self.banner.setObjectName("gBanner")
            self.banner.setText("中压侧无电源：X3 = ∞（正序按高+低压反推 X1/X2，零序仍按 X5 步进）")
        else:
            self.banner.setObjectName("gBannerOk")
            self.banner.setText("新三绕组模型：三侧三相最小二乘反推 X1/X2/X3；"
                                "零序 X5 步进解 X4/X6，逐档算 I_G 取最大")
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.banner.setVisible(True)
        self.warn.setText(
            "！ 零序联络 X5 取 %.5g 时 I_G 最大（最优档 X5=%.5g）" % (best["x5"], best["x5"]))
        self.note.setText(
            "新模型：正序三侧三相电流反推系统/联络正序阻抗；"
            "零序由高、中压单相电流在固定 X5 下解 X4/X6；遍历两侧故障取 I_G 大者，"
            "再在各 X5 档中取最大值。")
        self.note.setTextFormat(Qt.RichText)
        if hasattr(self, "level_hint"):
            self.level_hint.setText("")
        self.next_step.setText(_NEXT_STEP_HTML)
        self.next_step.setTextFormat(Qt.RichText)
        self.msg.setText("已算：I_G = %.3f kA（故障侧：%s）"
                         % (shown, "750 kV" if best["side"] == "H" else "330 kV"))

    def _set_diagrams(self, kw, res) -> None:
        if hasattr(self, "system_diagram"):
            self.system_diagram.set_model(
                None if res is None
                else self._diagram_model(kw, res, getattr(self, "_ground", None)))
        if hasattr(self, "pos_diagram"):
            model = None if res is None else self._seq_model(res)
            self.pos_diagram.set_model(model)
            self.zero_diagram.set_model(model)

    def _export_to_grounding_design(self) -> None:
        """把当前算出的 I_G 保存下来，留给接地设计模块导入。"""
        kw = getattr(self, "_last_kw", None) or {}
        ig = None
        extra = {}
        if kw.get("voltage_count") == 3:
            best = getattr(self, "_best3", None)
            if best is not None:
                ig = best.get("ig")
                extra = {"model": "三绕组新模型", "fault_side": best.get("side"),
                         "voltage_set": kw.get("voltage_set")}
            else:
                infl = getattr(self, "_three", None)
                if infl is not None:
                    ig = infl.ig_ground_ka
                    extra = {"model": "三绕组老算法", "fault_side": infl.fault_side,
                             "voltage_set": kw.get("voltage_set")}
        else:
            g = getattr(self, "_ground", None)
            if g is not None:
                ig = g.ig_ground_ka
                extra = {"model": "两级", "mode": getattr(g, "mode", ""),
                         "voltage_set": kw.get("voltage_set")}
        if ig is None:
            self.export_hint.setText("未导出：先算出结果")
            return
        try:
            import grounding_link
            gtype = grounding_link.grounding_type_from_levels(
                str(kw.get("voltage_set", "")).split("-"))
            extra["grounding_type"] = gtype
            path = grounding_link.export_ig(ig, **extra)
        except Exception as exc:  # noqa: BLE001
            self.export_hint.setText("导出失败：%s" % exc)
            return
        self.export_hint.setText("已导出接地：I_G = %.3f kA（%s）" % (ig, gtype))
        self.export_hint.setToolTip(str(path))

    def _export_book(self) -> None:
        """导出当前算例的 Word 计算书到桌面。"""
        res = getattr(self, "_result", None)
        kw = getattr(self, "_last_kw", None)
        if kw and kw.get("voltage_count") == 3:
            self._export_three_book()
            return
        if res is None or not kw:
            QMessageBox.information(self, "导出计算书", "先算出结果再导出。")
            return
        try:
            from grounding_docx import build_calcbook
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出计算书", "导出模块未加载：%s" % exc)
            return
        params = dict(
            u_n=res.voltage_kv,
            ik3=kw["ik3_ka"],
            ik1=kw["ik1_ka"],
            count=kw["count"],
            s_n=kw["capacity_mva"],
            uk=(("%.1f/%.1f/%.1f" % (kw["uk_hm"], kw["uk_hl"], kw["uk_ml"]))
                if kw.get("voltage_count") == 3 else kw["uk_percent"]),
            r_n=kw["neutral_resistor_ohm"],
            sf1=kw["sf1"],
            sf2=kw["sf2"],
        )
        desk = Path.home() / "Desktop"
        target = desk if desk.is_dir() else Path.cwd()
        name = "入地电流计算书_%gkV_%s.docx" % (res.voltage_kv, time.strftime("%Y%m%d_%H%M%S"))
        path = target / name
        try:
            build_calcbook(res, params, str(path))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", "%s" % exc)
            return
        self.msg.setText("计算书已导出：%s" % path)
        QMessageBox.information(self, "导出计算书", "已保存到：\n%s" % path)

    def _export_pns_book(self) -> None:
        """新三绕组模型计算书（正序 + 零序 X5 步进），带正序/零序图。"""
        pos = getattr(self, "_pos", None)
        zero = getattr(self, "_zero", None)
        best = getattr(self, "_best3", None)
        kw = getattr(self, "_last_kw", None)
        branches = getattr(self, "_branches3", None)
        if not pos or not zero or best is None or not kw:
            QMessageBox.information(self, "导出计算书", "先算出结果再导出。")
            return
        try:
            from grounding_docx_three import build_calcbook_pns
            import tempfile
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出计算书", "导出模块未加载：%s" % exc)
            return
        levels = [float(v) for v in str(kw["voltage_set"]).split("-") if v]
        u_h, u_m, u_l = levels[0], levels[1], levels[2]
        taps = [kw.get("tap_h_kv") or u_h, kw.get("tap_m_kv") or u_m,
                kw.get("tap_l_kv") or u_l]
        ib_h = 100.0 / (3 ** 0.5 * taps[0])
        ib_m = 100.0 / (3 ** 0.5 * taps[1])
        ib_l = 100.0 / (3 ** 0.5 * taps[2])
        params = dict(
            u_h=u_h, u_m=u_m, u_l=u_l,
            ik3h=kw["ik3_ka"], ik1h=kw["ik1_ka"],
            ik3m=kw["ik3m_ka"], ik1m=kw["ik1m_ka"], ik3l=kw["ik3l_ka"],
            count=kw["count"], capacity=kw["capacity_mva"],
            uk_hm=kw["uk_hm"], uk_hl=kw["uk_hl"], uk_ml=kw["uk_ml"],
            sf1=kw["sf1"], sf2=kw["sf2"],
            tap_h=taps[0], tap_m=taps[1], tap_l=taps[2],
            ib_h=ib_h, ib_m=ib_m, ib_l=ib_l,
            branches=list(branches or []),
        )
        tmp = Path(tempfile.mkdtemp(prefix="grounding_pns_"))
        images = []
        for widget, name in ((getattr(self, "pos_diagram", None), "pos.png"),
                             (getattr(self, "zero_diagram", None), "zero.png")):
            if widget is None:
                continue
            png = tmp / name
            widget.grab().save(str(png))
            images.append(str(png))
        desk = Path.home() / "Desktop"
        target = desk if desk.is_dir() else Path.cwd()
        path = target / ("三电压等级入地电流计算书_%s.docx" % time.strftime("%Y%m%d_%H%M%S"))
        try:
            build_calcbook_pns(pos, zero, best, params, str(path), images=images)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", "%s" % exc)
            return
        self.msg.setText("计算书已导出：%s" % path)
        QMessageBox.information(self, "导出计算书", "已保存到：\n%s" % path)

    def _export_three_book(self) -> None:
        """三电压等级（三绕组/自耦变）计算书，带正序、零序图。"""
        best = getattr(self, "_best3", None)
        if best is not None:
            self._export_pns_book()
            return
        si = getattr(self, "_three_si", None)
        items = getattr(self, "_three_items", [])
        kw = getattr(self, "_last_kw", None)
        if si is None or not items or not kw:
            QMessageBox.information(self, "导出计算书", "先算出结果再导出。")
            return
        try:
            from grounding_docx_three import build_calcbook_three
            import tempfile
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出计算书", "导出模块未加载：%s" % exc)
            return

        levels = [float(v) for v in str(kw["voltage_set"]).split("-") if v]
        u_h, u_m = levels[0], levels[1]
        u_l = levels[2] if len(levels) > 2 else None
        ib_h = 100.0 / (3 ** 0.5 * avg_voltage(u_h))
        ib_m = 100.0 / (3 ** 0.5 * avg_voltage(u_m))
        params = dict(
            u_h=u_h, u_m=u_m, u_l=u_l,
            ik3h=kw["ik3_ka"], ik1h=kw["ik1_ka"],
            ik3m=(kw["ik3m_ka"] if getattr(self, "_three_mid_grounded", True) else 0.0),
            ik1m=(kw["ik1m_ka"] if getattr(self, "_three_mid_grounded", True) else 0.0),
            count=kw["count"], capacity=kw["capacity_mva"],
            uk_hm=kw["uk_hm"], uk_hl=kw["uk_hl"], uk_ml=kw["uk_ml"],
            sf1=kw["sf1"], sf2=kw["sf2"],
            mode=("无源" if (not getattr(self, "_three_mid_grounded", True)
                            or getattr(self, "_three_mode", "") == "无源") else "有源"),
            ib_h=ib_h, ib_m=ib_m,
        )

        tmp = Path(tempfile.mkdtemp(prefix="grounding_book_"))
        images = []
        for widget, name in ((getattr(self, "pos_diagram", None), "pos.png"),
                             (getattr(self, "zero_diagram", None), "zero.png")):
            if widget is None:
                continue
            png = tmp / name
            widget.grab().save(str(png))
            images.append(str(png))

        desk = Path.home() / "Desktop"
        target = desk if desk.is_dir() else Path.cwd()
        path = target / ("三电压等级入地电流计算书_%s.docx" % time.strftime("%Y%m%d_%H%M%S"))
        try:
            build_calcbook_three(si, items, params, str(path), images=images)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", "%s" % exc)
            return
        self.msg.setText("计算书已导出：%s" % path)
        QMessageBox.information(self, "导出计算书", "已保存到：\n%s" % path)

    def _seq_model(self, res) -> dict:
        return dict(
            u_ph=res.u_ph_kv,
            x1_pu=res.x1_pu,
            xs0_pu=res.xs0_pu,
            xt0_pu=res.xt0_pu,
            ik3_pu=res.ik3_pu,
            in_ka=(res.in_pu_ka if res.in_pu_ka is not None else res.in_ka),
        )

    def _diagram_model(self, kw, res, ground=None, in_g=None) -> dict:
        key = self.set_combo.currentData() or ""
        levels = tuple(float(v) for v in str(key).split("-") if v)
        wiring = kw["wiring"]
        if wiring in ("YNin0d11", "YNa0d11"):
            kind = "auto"
        elif wiring in ("YNy0d11", "YNyn0d11") or len(levels) >= 3:
            kind = "triple"
        else:
            kind = "double"
        return dict(
            levels=levels,
            wiring=wiring,
            kind=kind,
            ground_hv=levels[0] >= 110.0,
            ground_mv=bool(len(levels) >= 3 and levels[1] >= 110.0),
            ik1=kw["ik1_ka"],
            in_=(in_g if in_g is not None else (None if ground is None else ground.ig_ground_ka)),
            trafo="%d×%g MVA" % (kw["count"], kw["capacity_mva"]),
            uk=(("%.1f/%.1f/%.1f" % (kw["uk_hm"], kw["uk_hl"], kw["uk_ml"]))
                if kw.get("voltage_count") == 3 else kw["uk_percent"]),
        )

    def _show_rule(self) -> None:
        """两级都非有效接地：不算 I_n，直接给出 4.2.1-2 的选取原则。"""
        self._result = None
        self.big.setText("—")
        self.banner.setVisible(False)
        self.two_grid.setVisible(True)
        self.three_grid.setVisible(False)
        self.unit.setVisible(False)
        self.formula.setText("本组合不计算 I<sub>n</sub>，按 4.2.1-2 选取入地电流 I<sub>g</sub>")
        self.formula.setTextFormat(Qt.RichText)
        self.chip.setObjectName("gChipWarn")
        self.chip.setText("非有效接地")
        self.chip.setToolTip("该组合两级都是非有效接地系统，不适用 4.2.1-1")
        self.chip.style().unpolish(self.chip)
        self.chip.style().polish(self.chip)
        self.chip.setVisible(True)
        for lab in self._detail.values():
            lab.setText("—")
        self.warn.setText(
            "！ 该组合两级都是非有效接地系统，不按 4.2.1-1 的 I_n 计算；"
            "入地对称电流按下面 4.2.1-2 的原则选取。"
        )
        self.note.setText(
            "<b>GB/T 50065-2011 4.2.1-2 选取原则</b><br/>"
            "· 装有自动跟踪补偿消弧装置（含非自动调节的消弧线圈）："
            "I<sub>g</sub> = 1.25 × 同一接地网中同一系统各消弧装置额定电流总和；<br/>"
            "· 不装自动跟踪补偿消弧装置：I<sub>g</sub> = 系统中断开最大一套自动跟踪补偿消弧装置"
            "或最长线路被切除时的最大可能残余电流；<br/>"
            "· 整个系统无接地装置：I<sub>g</sub> = 系统最大电容电流。<br/>"
            "确定 I<sub>g</sub> 后按 4.2.1-2 校核：R ≤ 120/I<sub>g</sub>，且 R ≤ 4 Ω。"
        )
        self.note.setTextFormat(Qt.RichText)
        self.next_step.setText(
            "确定 I<sub>g</sub> 后：I<sub>G</sub> = D<sub>f</sub>·I<sub>g</sub>，V = I<sub>G</sub>·R（按 4.2.1-2）")
        self.next_step.setTextFormat(Qt.RichText)
        self.msg.setText("不计算 I_n，按 4.2.1-2 选取入地电流。")
        if hasattr(self, "level_hint"):
            self.level_hint.setText("")

    def _show_error(self, message: str, short: str = "数据不自洽，暂不出数。") -> None:
        self._result = None
        self.big.setText("—")
        self.banner.setVisible(False)
        self.unit.setVisible(True)
        self.formula.setText(_FORMULA_HTML)
        self.formula.setTextFormat(Qt.RichText)
        self.chip.setVisible(False)
        for lab in self._detail.values():
            lab.setText("—")
        self.warn.setText("！ " + message.replace("\n", "  "))
        self.note.setText("")
        self.msg.setText(short)
        if hasattr(self, "level_hint"):
            self.level_hint.setText("")

    def _show_result(self, res, results=()) -> None:
        g = self._ground
        shown = g.ig_ground_ka if g is not None else res.in_ka
        self.big.setText("%.2f" % shown)
        self.unit.setVisible(True)
        self.formula.setText(_FORMULA_HTML)
        self.formula.setTextFormat(Qt.RichText)
        if res.effective_grounding:
            self.chip.setObjectName("gChip")
            self.chip.setText("有效接地")
            self.chip.setToolTip("Z0/Z1 = %.2f，在 X0/X1 ≤ 3 的口径内（IEEE 80 / DL/T 621）" % res.z0_z1)
        else:
            self.chip.setObjectName("gChipWarn")
            self.chip.setText("Z0/Z1 = %.2f" % res.z0_z1)
            self.chip.setToolTip("按 X0/X1 ≤ 3 口径已超出有效接地区间，请核对是否应走 4.2.1-2")
        self.chip.style().unpolish(self.chip)
        self.chip.style().polish(self.chip)
        self.chip.setVisible(True)

        def fmt(key: str, value: Optional[float], unit: str, dec: int = 4) -> str:
            return "—" if value is None else ("%.*f %s" % (dec, value, unit))

        self._detail["u_ph"].setText(fmt("u_ph", res.u_ph_kv, "kV", 2))
        self._detail["ratio"].setText("%.4f" % res.z0_z1)
        self._detail["i0"].setText("%.4f kA" % res.i0_ka)
        self._detail["rest"].setText("%.4f kA" % res.residual_ka)
        self._detail["share"].setText("%.1f %%" % (100.0 * res.ratio))
        self._detail["ik3_pu"].setText("—" if res.ik3_pu is None else "%.2f" % res.ik3_pu)
        self._detail["ik1_pu"].setText("—" if res.ik1_pu is None else "%.2f" % res.ik1_pu)
        self._detail["x1_pu"].setText("—" if res.x1_pu is None else "%.5f" % res.x1_pu)
        self._detail["x0_pu"].setText("—" if res.x0_pu is None else "%.5f" % res.x0_pu)
        self._detail["xt0_pu"].setText("∞" if res.xt0_pu is None else "%.5f" % res.xt0_pu)
        self._detail["xs0_pu"].setText("—" if res.xs0_pu is None else "%.5f" % res.xs0_pu)
        self._detail["ib"].setText("%.4f kA" % res.i_base_ka)
        if g is not None:
            self._detail["ig_in"].setText("%.4f kA" % g.ig_station)
            self._detail["ig_out"].setText("%.4f kA" % g.ig_outside)
            self._detail["ig"].setText("%.4f kA（%s）" % (g.ig_ka, g.mode))
            self._detail["iground"].setText("%.4f kA" % g.ig_ground_ka)

        self.warn.setText("\n".join("！ " + w for w in res.warnings))
        self.note.setText(
            "电抗统一用标幺值（教材口径）：S<sub>B</sub>=100 MVA、U<sub>B</sub>=%g kV（平均额定电压）；"
            "X<sub>T</sub><sup>*</sup>=(U<sub>k</sub>%%/100)(S<sub>B</sub>/S<sub>N</sub>)(U<sub>N</sub>/U<sub>B</sub>)²；"
            "X<sub>s1</sub><sup>*</sup>=1/I<sub>k3</sub><sup>*</sup>（三相只看高压侧、主变不在正序路径）；"
            "X<sub>0</sub><sup>*</sup>=X<sub>T</sub><sup>*</sup>·X<sup>(0)*</sup>/(X<sub>T</sub><sup>*</sup>−X<sup>(0)*</sup>)（X<sub>T</sub><sup>*</sup>=X<sub>T1</sub><sup>*</sup>/N，随台数变）；"
            "I<sub>n</sub> = I<sub>k1</sub>·X<sub>s0</sub><sup>*</sup>/(X<sub>s0</sub><sup>*</sup>+X<sub>T</sub><sup>*</sup>)；"
            "I<sub>G</sub> = D<sub>f</sub>·max[(I<sub>max</sub>−I<sub>n</sub>)·S<sub>f1</sub>, I<sub>n</sub>·S<sub>f2</sub>]，D<sub>f</sub>=1（暂不计衰减）。"
            % res.u_base_kv
        )
        self.note.setTextFormat(Qt.RichText)
        if len(results) > 1:
            self.level_hint.setText(
                "各级 I_G："
                + " ｜ ".join("%g kV → %.3f kA" % (r.voltage_kv, r.in_ka) for r in results)
                + "，取最大（%g kV）" % res.voltage_kv
            )
        elif results:
            self.level_hint.setText("计算级别：%g kV（该组合只有这一级是有效接地）" % res.voltage_kv)
        else:
            self.level_hint.setText("")
        self.next_step.setText(_NEXT_STEP_HTML)
        self.next_step.setTextFormat(Qt.RichText)
        self.msg.setText("已算：I_G = %.3f kA" % shown)























































































