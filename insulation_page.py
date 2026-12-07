# -*- coding: utf-8 -*-
"""「设备绝缘水平 · 海拔修正」页面（大肥鱼工作台的一个模块）。

对外只暴露 InsulationPage：

    page = InsulationPage()
    page.closed.connect(main_window.close_module)

界面：顶部海拔 / 场所，左侧单选电压等级，右侧出表。
数据表在 `insulation_calc/insulation/tables.py`，当前为空，
本页会明确显示"数据待录入"，不做任何推测。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import List, Optional

from PyQt6.QtCore import QMimeData, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont
from PyQt6.QtWidgets import (
    QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox, QFileDialog,
    QFrame, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
    QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

# 平台字体：Windows 雅黑 / macOS 苹方 / Linux 思源黑体
_UI_FONT = ("Microsoft YaHei UI" if sys.platform == "win32"
            else "PingFang SC" if sys.platform == "darwin"
            else "Noto Sans CJK SC")


def _pkg_dir() -> Path:
    """找到 insulation_calc 目录（源码运行 / PyInstaller 打包都管用）。"""
    here = Path(__file__).resolve().parent
    roots = [Path(getattr(sys, "_MEIPASS", here)), here, here.parent]
    for root in roots:
        cand = root / "insulation_calc"
        if (cand / "insulation" / "__init__.py").is_file():
            return cand
    return here / "insulation_calc"


_PKG_DIR = _pkg_dir()
if str(_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(_PKG_DIR))

try:
    from insulation import compute as compute_levels
    from insulation import supported_voltages
    _IMPORT_ERROR = ""
except Exception as exc:                      # pragma: no cover
    compute_levels = None
    supported_voltages = None
    _IMPORT_ERROR = str(exc)

# 常用电压（升序），左边列表就按这个顺序
MAIN_VOLTAGES = ["10", "35", "66", "110", "220", "330", "500"]
OTHER_VOLTAGES = ["3", "6", "15", "20", "750", "1000"]
DEFAULT_VOLTAGE = "110"


class InsulationPage(QWidget):
    closed = pyqtSignal()
    spoke = pyqtSignal(str)
    working = pyqtSignal()          # 开始重算（桌宠「思考」）
    computed = pyqtSignal(int)      # 出表成功，参数是表行数
    failed = pyqtSignal(str)        # 真算不出来的错误

    # 字号与净距页一致（1080p 下 9pt 偏小）
    PAGE_QSS = """
QLabel#panelTitle { font-size: 15pt; }
QLabel#panelSub { font-size: 11pt; }
QPushButton#backBtn { font-size: 11pt; }
QListWidget#voltList { font-size: 11pt; }
QTableWidget#levelTable { font-size: 11pt; }
QHeaderView::section { font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QLabel#tableCaption { font-size: 11pt; }
QPushButton#toolBtn { font-size: 11pt; }
QPushButton#stepBtn { font-size: 15pt; }
QSpinBox#altSpin { font-size: 11pt; }
QComboBox#placeCombo { font-size: 11pt; }
QPlainTextEdit#notes { font-size: 10.5pt; }
"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._result = None
        self._last_said = ""
        self._build()
        self.setStyleSheet(self.PAGE_QSS.replace("Microsoft YaHei UI", _UI_FONT))
        if _IMPORT_ERROR:
            self.caption.setText(f"绝缘水平模块加载失败：{_IMPORT_ERROR}")
            self.failed.emit(f"绝缘水平模块加载失败：{_IMPORT_ERROR}")
            for widget in (self.list, self.spin, self.place):
                widget.setEnabled(False)
        else:
            self._select_initial()
            self._rebuild()

    # ------------------------------------------------------------ 搭界面
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 8, 20, 12)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel("设备绝缘水平 · 海拔修正")
        title.setObjectName("panelTitle")
        sub = QLabel("GB 311.1-2012")
        sub.setObjectName("panelSub")
        sub.setContentsMargins(0, 7, 0, 0)
        back = QPushButton("退出")
        back.setObjectName("backBtn")
        back.setFixedSize(86, 32)
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.clicked.connect(self.closed.emit)
        head.addWidget(title)
        head.addWidget(sub)
        head.addStretch(1)
        head.addWidget(back)
        root.addLayout(head)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        alt_label = QLabel("海拔")
        alt_label.setObjectName("panelSub")
        self.spin = QSpinBox()
        self.spin.setObjectName("altSpin")
        self.spin.setRange(0, 6000)
        self.spin.setSingleStep(100)
        self.spin.setSuffix(" m")
        self.spin.setValue(1000)
        self.spin.setFixedWidth(104)
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.spin.valueChanged.connect(self._clear_selection)
        self.spin.valueChanged.connect(self._rebuild)
        self.minus_btn = self._step("−", self.spin.stepDown)
        self.plus_btn = self._step("+", self.spin.stepUp)

        place_label = QLabel("场所")
        place_label.setObjectName("panelSub")
        self.place = QComboBox()
        self.place.setObjectName("placeCombo")
        self.place.addItems(["户外（湿试）", "户内（干试）"])
        self.place.setFixedWidth(118)
        self.place.currentIndexChanged.connect(self._rebuild)

        self.msg = QLabel("")
        self.msg.setObjectName("panelSub")
        self.msg.setMaximumWidth(330)

        self.copy_btn = self._tool("复制表", self._copy)
        self.csv_btn = self._tool("导出 CSV", self._export_csv)

        tools.addWidget(alt_label)
        tools.addWidget(self.minus_btn)
        tools.addWidget(self.spin)
        tools.addWidget(self.plus_btn)
        tools.addSpacing(10)
        tools.addWidget(place_label)
        tools.addWidget(self.place)
        tools.addStretch(1)
        tools.addWidget(self.msg)
        tools.addWidget(self.copy_btn)
        tools.addWidget(self.csv_btn)
        root.addLayout(tools)

        body = QHBoxLayout()
        body.setSpacing(12)

        self.list = QListWidget()
        self.list.setObjectName("voltList")
        self.list.setFixedWidth(150)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.currentItemChanged.connect(lambda *_: self._rebuild())
        self._populate()
        body.addWidget(self.list)

        self.caption = QLabel("")
        self.caption.setObjectName("tableCaption")
        self.table = QTableWidget()
        self.table.setObjectName("levelTable")
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setVisible(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setWordWrap(True)
        self.table.setShowGrid(True)

        self.note = QPlainTextEdit()
        self.note.setObjectName("notes")
        self.note.setReadOnly(True)
        self.note.setFixedHeight(92)
        self.note.setVisible(False)

        holder = QWidget()
        holder_lay = QVBoxLayout(holder)
        holder_lay.setContentsMargins(0, 0, 0, 0)
        holder_lay.setSpacing(6)
        holder_lay.addWidget(self.caption)
        holder_lay.addWidget(self.table)
        holder_lay.addStretch(1)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("tableScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(holder)

        right_col = QVBoxLayout()
        right_col.setSpacing(8)
        right_col.addWidget(self.scroll, 1)
        right_col.addWidget(self.note)
        body.addLayout(right_col, 1)
        root.addLayout(body, 1)

    def _clear_selection(self, _value: int = 0) -> None:
        try:
            self.spin.lineEdit().deselect()
        except Exception:
            pass

    def _step(self, text: str, slot) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("stepBtn")
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setFixedSize(32, 34)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: (slot(), self._clear_selection()))
        return btn

    def _tool(self, text: str, slot) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("toolBtn")
        btn.setFixedHeight(34)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(slot)
        return btn

    def _populate(self) -> None:
        for title, voltages in (("常用电压", MAIN_VOLTAGES),
                                ("其他电压", OTHER_VOLTAGES)):
            section = QListWidgetItem(title)
            section.setFlags(Qt.ItemFlag.NoItemFlags)
            font = section.font()
            font.setBold(True)
            section.setFont(font)
            self.list.addItem(section)
            for voltage in voltages:
                item = QListWidgetItem(f"{voltage}kV")
                item.setData(Qt.ItemDataRole.UserRole, voltage)
                self.list.addItem(item)

    def _select_initial(self) -> None:
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == DEFAULT_VOLTAGE:
                self.list.setCurrentItem(item)
                return

    def _current_voltage(self) -> Optional[str]:
        item = self.list.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    # ------------------------------------------------------------ 计算
    def _rebuild(self) -> None:
        if compute_levels is None:
            return
        voltage = self._current_voltage()
        if voltage is None:
            self._clear_table()
            self.caption.setText("左侧选一个电压等级")
            return

        self.working.emit()
        try:
            result = compute_levels(voltage, self.spin.value(),
                                    indoor=self.place.currentIndex() == 1)
        except ValueError as exc:
            self._result = None
            self._clear_table()
            self.caption.setText(f"算不出来：{exc}")
            self.failed.emit(str(exc))
            return

        self._result = result
        self._fill(result)
        self.caption.setText(result.title)

        if result.has_data:
            self.computed.emit(len(result.items))
            self.spoke.emit(
                f"{result.voltage_label} 采用 {result.standard} 表"
                f"{'3' if result.voltage_kv >= 330 else '2'}（"
                f"{'范围 II' if result.voltage_kv >= 330 else '范围 I'}）")
        # 数据为空时不说话、不报错，界面上已经写清楚了

        notes: List[str] = list(result.notes) + list(result.warnings)
        self.note.setPlainText("\n".join(f"· {n}" for n in notes))
        self.note.setVisible(bool(notes))
        self.copy_btn.setEnabled(result.has_data)
        self.csv_btn.setEnabled(result.has_data)

    def _fill(self, result) -> None:
        matrix = result.matrix()
        self.table.clear()
        self.table.clearSpans()
        self.table.setColumnCount(len(matrix[0]))
        self.table.setHorizontalHeaderLabels(matrix[0])

        bold = QFont(self.table.font())
        bold.setBold(True)
        center = Qt.AlignmentFlag.AlignCenter
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        if len(matrix) == 1:
            # 没数据也要说清楚，别给一张白板
            self.table.setRowCount(1)
            item = QTableWidgetItem(
                "该电压等级的绝缘水平数据尚未录入（等主人给表样与数值）")
            item.setTextAlignment(center)
            item.setForeground(QBrush(QColor("#8AA6A3")))
            self.table.setItem(0, 0, item)
            self.table.setSpan(0, 0, 1, len(matrix[0]))
        else:
            self.table.setRowCount(len(matrix) - 1)
            for row, values in enumerate(matrix[1:]):
                for col, text in enumerate(values):
                    item = QTableWidgetItem(text)
                    item.setToolTip(text)
                    item.setTextAlignment(center if col in (2, 3, 4) else left)
                    self.table.setItem(row, col, item)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 120)
        self.table.setColumnWidth(1, 130)
        for col in (2, 3, 4):
            self.table.setColumnWidth(col, 96)
        self.table.resizeRowsToContents()
        self._fit_height()
        QTimer.singleShot(0, self._refit)

    def _fit_height(self) -> None:
        if self.table.rowCount() == 0:
            return
        height = self.table.horizontalHeader().height()
        height += sum(self.table.rowHeight(r) for r in range(self.table.rowCount()))
        height += 4
        self.table.setFixedHeight(height)

    def resizeEvent(self, event) -> None:      # noqa: N802 (Qt 命名)
        super().resizeEvent(event)
        QTimer.singleShot(0, self._refit)

    def _refit(self) -> None:
        if self.table.rowCount():
            self.table.resizeRowsToContents()
            self._fit_height()

    def _clear_table(self) -> None:
        self.table.clear()
        self.table.setRowCount(0)
        self.table.setColumnCount(0)

    # ------------------------------------------------------------ 复制 / 导出
    def _flash(self, text: str) -> None:
        self.msg.setText(text)
        QTimer.singleShot(2600, lambda: self.msg.setText(""))

    def _matrix(self) -> List[List[str]]:
        if self._result is None or not self._result.has_data:
            return []
        return self._result.matrix()

    def _copy(self) -> None:
        matrix = self._matrix()
        if not matrix:
            return
        lines = ["\t".join(row) for row in matrix]
        mime = QMimeData()
        mime.setHtml(self._to_html(matrix))
        mime.setText("\n".join(lines))
        QApplication.clipboard().setMimeData(mime)
        self._flash("已复制（粘到 Word 是表格）")

    def _to_html(self, matrix: List[List[str]]) -> str:
        def esc(text: str) -> str:
            return (str(text).replace("&", "&amp;").replace("<", "&lt;")
                    .replace(">", "&gt;"))

        cells = "".join(
            "<tr>" + "".join(
                f'<td style="border:1px solid #000;padding:3px;">{esc(c)}</td>'
                for c in row) + "</tr>"
            for row in matrix)
        return ('<table cellspacing="0" cellpadding="3" style="border-collapse:'
                'collapse;">' + cells + "</table>")

    def _export_csv(self) -> None:
        matrix = self._matrix()
        if not matrix:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出绝缘水平", "设备绝缘水平.csv", "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                csv.writer(fh).writerows(matrix)
        except OSError as exc:
            self._flash(f"写文件失败：{exc}")
            return
        self._flash(f"已导出：{path}")
