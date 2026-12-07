# -*- coding: utf-8 -*-
"""「设备绝缘水平 · 海拔修正」页面（大肥鱼工作台的一个模块）。

对外只暴露 InsulationPage：

    page = InsulationPage()
    page.closed.connect(main_window.close_module)

界面：顶部选海拔段，左侧单选电压等级，右侧出表。
数据来自 Q/GDW 13001-2025：内绝缘取表 3/4/5 额定值，外绝缘取附录 D。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import List, Optional

from PyQt6.QtCore import QMimeData, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetrics
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame,
    QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
    QPlainTextEdit, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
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
    from insulation import band_label, bands, compute as compute_levels
    from insulation import supported_voltages
    _IMPORT_ERROR = ""
except Exception as exc:                      # pragma: no cover
    compute_levels = None
    band_label = bands = supported_voltages = None
    _IMPORT_ERROR = str(exc)

# 常用电压（升序），左边列表就按这个顺序
MAIN_VOLTAGES = ["10", "35", "66", "110", "220", "330", "500"]
OTHER_VOLTAGES = ["6", "20", "750", "1000"]
DEFAULT_VOLTAGE = "110"
DEFAULT_BAND = "base"


class InsulationPage(QWidget):
    closed = pyqtSignal()
    spoke = pyqtSignal(str)
    working = pyqtSignal()          # 开始重算（桌宠「思考」）
    computed = pyqtSignal(int)      # 出表成功，参数是行数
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
QComboBox#bandCombo { font-size: 11pt; }
QPlainTextEdit#notes { font-size: 10.5pt; }
"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._result = None
        self._build()
        self.setStyleSheet(self.PAGE_QSS.replace("Microsoft YaHei UI", _UI_FONT))
        if _IMPORT_ERROR:
            self.caption.setText(f"绝缘水平模块加载失败：{_IMPORT_ERROR}")
            self.failed.emit(f"绝缘水平模块加载失败：{_IMPORT_ERROR}")
            for widget in (self.list, self.band_combo):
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
        sub = QLabel("Q/GDW 13001-2025")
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
        band_title = QLabel("海拔段")
        band_title.setObjectName("panelSub")
        self.band_combo = QComboBox()
        self.band_combo.setObjectName("bandCombo")
        self.band_combo.setFixedWidth(186)
        if bands is not None:
            for key in bands():
                self.band_combo.addItem(band_label(key), key)
        self.band_combo.currentIndexChanged.connect(self._rebuild)

        self.msg = QLabel("")
        self.msg.setObjectName("panelSub")
        self.msg.setMaximumWidth(300)
        self.copy_btn = self._tool("复制表", self._copy)
        self.csv_btn = self._tool("导出 CSV", self._export_csv)

        tools.addWidget(band_title)
        tools.addWidget(self.band_combo)
        tools.addStretch(1)
        tools.addWidget(self.msg)
        tools.addWidget(self.copy_btn)
        tools.addWidget(self.csv_btn)
        root.addLayout(tools)

        body = QHBoxLayout()
        body.setSpacing(12)

        self.list = QListWidget()
        self.list.setObjectName("voltList")
        self.list.setFixedWidth(126)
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
        self.table.setWordWrap(False)
        self.table.setShowGrid(True)

        self.note = QPlainTextEdit()
        self.note.setObjectName("notes")
        self.note.setReadOnly(True)
        self.note.setFixedHeight(96)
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

    def _tool(self, text: str, slot) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("toolBtn")
        btn.setFixedHeight(34)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(slot)
        return btn

    def _populate(self) -> None:
        for title, voltages in (("常用", MAIN_VOLTAGES), ("其他", OTHER_VOLTAGES)):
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

    def _current_band(self) -> str:
        return self.band_combo.currentData() or DEFAULT_BAND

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
            result = compute_levels(voltage, self._current_band())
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
            self.computed.emit(len(result.rows))
            self.spoke.emit(
                f"{result.voltage_kv}kV 取 {result.band_label} 段"
                f"（Q/GDW 13001-2025 附录 D）")
        self.copy_btn.setEnabled(result.has_data)
        self.csv_btn.setEnabled(result.has_data)

        notes = list(result.notes)
        self.note.setPlainText("\n".join(f"· {n}" for n in notes))
        self.note.setVisible(bool(notes))

    def _fill(self, result) -> None:
        matrix = result.matrix()
        self.table.clear()
        self.table.clearSpans()
        self.table.setRowCount(len(matrix) - 1)
        self.table.setColumnCount(len(matrix[0]))
        self.table.setHorizontalHeaderLabels(matrix[0])

        center = Qt.AlignmentFlag.AlignCenter
        for row, values in enumerate(matrix[1:]):
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                item.setTextAlignment(center)
                self.table.setItem(row, col, item)

        # 电压类型列：每两行（内绝缘 / 外绝缘）合并
        row = 0
        while row + 1 < self.table.rowCount():
            self.table.setSpan(row, 0, 2, 1)
            row += 2

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setStretchLastSection(False)
        metrics = QFontMetrics(header.font())
        self.table.setColumnWidth(0, max(76, metrics.horizontalAdvance("电压类型") + 16))
        self.table.setColumnWidth(1, max(74, metrics.horizontalAdvance("绝缘部位") + 16))
        for col in range(2, len(matrix[0])):
            need = metrics.horizontalAdvance(matrix[0][col]) + 18
            self.table.setColumnWidth(col, max(90, need))
        self.table.verticalHeader().setDefaultSectionSize(36)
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
        self.table.clearSpans()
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
                f'<td style="border:1px solid #000;padding:3px;text-align:center;">'
                f'{esc(c)}</td>'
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
