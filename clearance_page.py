# -*- coding: utf-8 -*-
"""「配电装置净距 · 海拔修正」页面（大肥鱼工作台的一个模块）。

对外只暴露 ClearancePage：

    page = ClearancePage()
    page.closed.connect(main_window.close_module)

界面：左上角海拔，左侧勾选电压×场所，右侧出表（两级表头 + E 行），
底部一行提示（外推、66kV 偏移、750kV 档位等）。
"""

from __future__ import annotations

import csv
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

from PyQt5.QtCore import QByteArray, QMimeData, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont
from PyQt5.QtWidgets import (
    QAbstractItemView, QAbstractSpinBox, QApplication, QFileDialog, QFrame,
    QHBoxLayout,
    QHeaderView, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit,
    QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from ui_widgets import SelectAllSpin

# 平台字体：Windows 雅黑 / macOS 苹方 / Linux 思源黑体
_UI_FONT = ("Microsoft YaHei UI" if sys.platform == "win32"
            else "PingFang SC" if sys.platform == "darwin"
            else "Noto Sans CJK SC")


def _pkg_dir() -> Path:
    """找到 clearance_calc 目录（源码运行 / PyInstaller 单文件都管用）。"""
    here = Path(__file__).resolve().parent
    roots = [Path(getattr(sys, "_MEIPASS", here)), here, here.parent]
    for root in roots:
        cand = root / "clearance_calc"
        if (cand / "clearance" / "__init__.py").is_file():
            return cand
    return here / "clearance_calc"


_PKG_DIR = _pkg_dir()
if str(_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(_PKG_DIR))

try:
    from clearance import build_cad_lisp, build_tables, supported_voltages
    _IMPORT_ERROR = ""
except Exception as exc:                      # pragma: no cover
    build_cad_lisp = None
    build_tables = None
    supported_voltages = None
    _IMPORT_ERROR = str(exc)

HEADER_ROWS = 2
DEFAULT_COLUMNS = {
    ("110J", True), ("110J", False),
    ("35", True), ("35", False),
    ("10", True), ("10", False),
}

# 列表分组：常用的中高压 → 0.4kV 独立表 → 其他电压
MAIN_VOLTAGES = ["10", "35", "66", "110J", "330J", "500J", "750"]
OTHER_VOLTAGES = ["3", "6", "15", "20", "220J"]

GB_NOTE_PREFIX = "0.4kV 用 GB 50053-2013 表 4.2.1 的独立行项目"


def rule_hint(voltage: str, altitude_m: int = 1000) -> str:
    """统一句式：「xxkV采用 xxx（规范号）修正」。

    35~330kV 在 4000m 以上会切到 Q/GDW 的表 6/表 7，所以按当前海拔给准话。
    """
    v = voltage[:-1] if voltage.endswith("J") else voltage      # 显示时去掉 J
    if voltage == "0.4":
        return "0.4kV采用表4.2.1（GB 50053-2013）修正"
    if voltage in ("3", "15"):
        return f"{v}kV采用1%/100m（GB 50053-2013）修正"
    if voltage in ("6", "10", "20"):
        return f"{v}kV采用表6（Q/GDW 13001-2025）修正"
    if voltage == "750":
        return "750kV采用表A.0.2-1（DL/T 5352-2018）修正"
    if voltage == "500J":
        return "500kV采用附录A（DL/T 5352-2018）修正"
    if altitude_m > 4000:                       # 35/66/110J/220J/330J 在 4km 以上转 13001
        table = "表7" if v in ("220", "330") else "表6"
        return f"{v}kV采用{table}（Q/GDW 13001-2025）修正"
    return f"{v}kV采用附录A（DL/T 5352-2018）修正"


def _kv(voltage: str) -> float:
    """'110J' → 110.0。"""
    return float(voltage[:-1] if voltage.endswith("J") else voltage)


def _vtext(voltage: str) -> str:
    """110J → 110kV(J)，35 → 35kV。"""
    if voltage.endswith("J"):
        return f"{voltage[:-1]}kV(J)"
    return f"{voltage}kV"


class _VoltageList(QListWidget):
    """整行任意位置点击都能勾选，不必非点在勾选框上。"""

    def mousePressEvent(self, event) -> None:      # noqa: N802 (Qt 命名)
        if event.button() == Qt.LeftButton:
            item = self.itemAt(event.pos())
            if item is not None and item.flags() & Qt.ItemIsUserCheckable:
                item.setCheckState(
                    Qt.Unchecked
                    if item.checkState() == Qt.Checked
                    else Qt.Checked)
                event.accept()
                return
        super().mousePressEvent(event)


class ClearancePage(QWidget):
    closed = pyqtSignal()
    spoke = pyqtSignal(str)
    working = pyqtSignal()          # 开始重算（用于桌宠「思考」表情）
    computed = pyqtSignal(int)      # 出表成功，参数是表数量
    failed = pyqtSignal(str)        # 算不出来，参数是原因

    # 本页字号整体 +2pt：1080p 下原来的 9pt 看着太小
    PAGE_QSS = """
QLabel#panelTitle { font-size: 15pt; }
QLabel#panelSub { font-size: 11pt; }
QPushButton#backBtn { font-size: 11pt; }
QListWidget#voltList { font-size: 11pt; }
QTableWidget#clearTable { font-size: 11pt; }
QHeaderView::section { font-family: "Microsoft YaHei UI"; font-size: 10pt; }
QLabel#tableCaption { font-size: 11pt; }
QPushButton#toolBtn { font-size: 11pt; }
QPushButton#stepBtn { font-size: 15pt; }
QSpinBox#altSpin { font-size: 11pt; }
QPlainTextEdit#notes { font-size: 10.5pt; }
"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._loading = False
        self._fitting = False
        self._tables: List[object] = []
        self._main_table = None
        self._lv_table = None
        self._last_calcs = {}        # {(电压, 户内?): 上次说过的规范句}
        self._last_said = ""
        self._last_said_at = 0.0
        self._first_render = True
        self._build()
        self.setStyleSheet(self.PAGE_QSS.replace("Microsoft YaHei UI", _UI_FONT))
        if _IMPORT_ERROR:
            self.caption.setText(f"净距模块加载失败：{_IMPORT_ERROR}")
            self.failed.emit(f"净距模块加载失败：{_IMPORT_ERROR}")
            self.list.setEnabled(False)
            self.spin.setEnabled(False)
            for btn in (self.all_btn, self.none_btn, self.csv_btn,
                        self.copy_btn, self.cad_btn):
                btn.setEnabled(False)
        else:
            self._rebuild()

    # ------------------------------------------------------------ 搭界面
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 8, 20, 12)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel("配电装置净距 · 海拔修正")
        title.setObjectName("panelTitle")
        sub = QLabel("DL/T 5352-2018 / GB 50053-2013 / Q/GDW 13001-2025")
        sub.setObjectName("panelSub")
        sub.setContentsMargins(0, 7, 0, 0)
        back = QPushButton("退出")
        back.setObjectName("backBtn")
        back.setFixedSize(86, 32)
        back.setCursor(Qt.PointingHandCursor)
        back.clicked.connect(self.closed.emit)
        head.addWidget(title)
        head.addWidget(sub)
        head.addStretch(1)
        head.addWidget(back)
        root.addLayout(head)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        label = QLabel("海拔")
        label.setObjectName("panelSub")
        self.spin = SelectAllSpin()
        self.spin.setObjectName("altSpin")
        self.spin.setRange(0, 6000)
        self.spin.setSingleStep(100)
        self.spin.setSuffix(" m")
        self.spin.setValue(3000)
        self.spin.setFixedWidth(104)
        self.spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        # 只有点进输入框才拿焦点，否则一启动整段数字会被全选、看着像坏掉
        self.spin.setFocusPolicy(Qt.ClickFocus)
        self.spin.valueChanged.connect(self._clear_selection)
        self.spin.valueChanged.connect(self._rebuild)
        self.minus_btn = self._step("−", self.spin.stepDown)
        self.plus_btn = self._step("+", self.spin.stepUp)

        self.all_btn = self._tool("全选", self._check_all)
        self.none_btn = self._tool("清空", self._clear_all)
        self.csv_btn = self._tool("导出 CSV", self._export_csv)
        self.doc_btn = self._tool("导出 Word", self._export_word)
        self.copy_btn = self._tool("复制表", self._copy_table)
        self.cad_btn = self._tool("导出到CAD", self._copy_cad)

        self.msg = QLabel("")
        self.msg.setObjectName("panelSub")
        self.msg.setMaximumWidth(430)      # 导出路径太长时别把按钮挤走

        tools.addWidget(label)
        tools.addWidget(self.minus_btn)
        tools.addWidget(self.spin)
        tools.addWidget(self.plus_btn)
        tools.addSpacing(10)
        tools.addWidget(self.all_btn)
        tools.addWidget(self.none_btn)
        tools.addStretch(1)
        tools.addWidget(self.msg)
        tools.addWidget(self.copy_btn)
        tools.addWidget(self.cad_btn)
        tools.addWidget(self.csv_btn)
        tools.addWidget(self.doc_btn)
        root.addLayout(tools)

        body = QHBoxLayout()
        body.setSpacing(12)

        self.list = _VoltageList()
        self.list.setObjectName("voltList")
        self.list.setFixedWidth(214)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setSelectionMode(QAbstractItemView.NoSelection)
        self.list.itemChanged.connect(self._on_item_changed)
        self._populate()
        body.addWidget(self.list)

        self.caption = QLabel("")
        self.caption.setObjectName("tableCaption")
        self.table = self._make_table()

        self.lv_caption = QLabel("")
        self.lv_caption.setObjectName("tableCaption")
        self.lv_copy_btn = self._tool("复制", self._copy_lv)
        self.lv_csv_btn = self._tool("导出 CSV", self._export_lv_csv)
        self.lv_doc_btn = self._tool("导出 Word", self._export_lv_word)
        for btn in (self.lv_copy_btn, self.lv_csv_btn, self.lv_doc_btn):
            btn.setFixedHeight(30)
        self.lv_header = QWidget()
        lv_lay = QHBoxLayout(self.lv_header)
        lv_lay.setContentsMargins(0, 0, 0, 0)
        lv_lay.setSpacing(6)
        lv_lay.addWidget(self.lv_caption)
        lv_lay.addStretch(1)
        lv_lay.addWidget(self.lv_copy_btn)
        lv_lay.addWidget(self.lv_csv_btn)
        lv_lay.addWidget(self.lv_doc_btn)
        self.lv_table = self._make_table()
        self.lv_header.setVisible(False)
        self.lv_table.setVisible(False)

        holder = QWidget()
        holder_lay = QVBoxLayout(holder)
        holder_lay.setContentsMargins(0, 0, 0, 0)
        holder_lay.setSpacing(6)
        holder_lay.addWidget(self.caption)
        holder_lay.addWidget(self.table)
        holder_lay.addWidget(self.lv_header)
        holder_lay.addWidget(self.lv_table)
        holder_lay.addStretch(1)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("tableScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidget(holder)

        self.note = QPlainTextEdit()
        self.note.setObjectName("notes")
        self.note.setReadOnly(True)
        self.note.setFixedHeight(100)
        self.note.setVisible(False)

        # 提示行跟表格对齐（不再横跨到左边的勾选区下方）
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
        btn.setFocusPolicy(Qt.NoFocus)
        btn.setFixedSize(32, 34)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda: (slot(), self._clear_selection()))
        return btn

    def _tool(self, text: str, slot) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("toolBtn")
        btn.setFixedHeight(34)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(slot)
        return btn

    def _make_table(self) -> QTableWidget:
        table = QTableWidget()
        table.setObjectName("clearTable")
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setWordWrap(True)
        table.setShowGrid(True)
        return table

    def _populate(self) -> None:
        self._loading = True
        self._add_group("中高压（主表）", MAIN_VOLTAGES)
        self._add_group("0.4kV（单独一张表）", ["0.4"])
        self._add_group("其他电压", OTHER_VOLTAGES)
        self._loading = False

    def _add_group(self, title: str, voltages: List[str]) -> None:
        self.list.addItem(self._section(title))
        indoor = set(supported_voltages("indoor"))
        for voltage in voltages:
            for is_indoor in (True, False):        # 户内在前，和表格一致
                if is_indoor and voltage != "0.4" and voltage not in indoor:
                    continue
                self._add_item(voltage, is_indoor)

    def _section(self, text: str) -> QListWidgetItem:
        item = QListWidgetItem(text)
        item.setFlags(Qt.NoItemFlags)
        font = item.font()
        font.setBold(True)
        item.setFont(font)
        return item

    def _add_item(self, voltage: str, is_indoor: bool) -> None:
        item = QListWidgetItem(
            f"{_vtext(voltage)} · {'户内' if is_indoor else '户外'}")
        item.setData(Qt.UserRole, (voltage, is_indoor))
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        checked = (voltage, is_indoor) in DEFAULT_COLUMNS
        item.setCheckState(Qt.Checked if checked
                           else Qt.Unchecked)
        self.list.addItem(item)

    # ------------------------------------------------------------ 交互
    def _on_item_changed(self, _item) -> None:
        if not self._loading:
            self._rebuild()


    def _set_all(self, checked: bool) -> None:
        self._loading = True
        state = Qt.Checked if checked else Qt.Unchecked
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.flags() & Qt.ItemIsUserCheckable:
                item.setCheckState(state)
        self._loading = False
        self._rebuild()

    def _check_all(self) -> None:
        self._set_all(True)

    def _clear_all(self) -> None:
        self._set_all(False)

    def _selected(self) -> List[Tuple[str, bool]]:
        out: List[Tuple[str, bool]] = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.checkState() == Qt.Checked:
                out.append(item.data(Qt.UserRole))
        return out

    # ------------------------------------------------------------ 计算
    def _rebuild(self) -> None:
        if build_tables is None:
            return
        self.working.emit()
        columns = self._selected()
        columns.sort(key=lambda c: (-_kv(c[0]), 0 if c[1] else 1))

        # 逐"计算"（电压×场所）比对：新勾上的、或海拔变了导致规范换了的，都要说
        altitude = self.spin.value()
        current = {(v, indoor): rule_hint(v, altitude) for v, indoor in columns}
        batch = [(v, text) for (v, _indoor), text in current.items()
                 if self._last_calcs.get((v, _indoor)) != text]
        self._last_calcs = current

        if not columns:
            self._first_render = False
            self._clear_tables()
            self.table.setVisible(False)
            self.caption.setText("勾选左侧至少一列，这里出表")
            self.caption.setVisible(True)
            for btn in (self.copy_btn, self.csv_btn, self.doc_btn,
                        self.cad_btn):
                btn.setEnabled(False)
            return
        try:
            tables = build_tables(self.spin.value(), columns)
        except ValueError as exc:
            self._clear_tables()
            self.caption.setText(f"算不出来：{exc}")
            self.cad_btn.setEnabled(False)
            self.failed.emit(str(exc))
            return
        self._tables = tables
        self.cad_btn.setEnabled(True)
        # 先报「算完了」，宿主把它并到下面这段规范播报的最前面一起说
        self.computed.emit(len(tables))

        # 同一句在 2 秒内不重复念（户内/户外连着勾时只念一次）
        now = time.monotonic()
        if batch and not self._first_render:
            texts: List[str] = []
            for voltage, text in sorted(batch, key=lambda item: _kv(item[0])):
                if text not in texts:       # 同一句（户内/户外同规范）只列一次
                    texts.append(text)
            message = "\n".join(texts)
            if (message == self._last_said
                    and now - self._last_said_at < 2.0):
                message = ""
            if message:
                self._last_said = message
                self._last_said_at = now
                self.spoke.emit(message)            # 一次说完，不再逐条排队
        self._first_render = False

        main = [t for t in tables if t.scheme == "dlt"]
        low = [t for t in tables if t.scheme == "gb"]
        self._main_table = main[0] if main else None
        self._lv_table = low[0] if low else None

        if self._main_table:
            self._fill(self.table, self._main_table)
            self.caption.setText(self._main_table.title)
            self.caption.setVisible(True)
            self.table.setVisible(True)
        else:
            self.table.setVisible(False)
            self.caption.setVisible(False)
        for btn in (self.copy_btn, self.csv_btn, self.doc_btn):
            btn.setEnabled(self._main_table is not None)

        if self._lv_table:
            self._fill(self.lv_table, self._lv_table)
            self.lv_caption.setText(self._lv_table.title)
            self.lv_header.setVisible(True)
            self.lv_table.setVisible(True)
        else:
            self.lv_header.setVisible(False)
            self.lv_table.setVisible(False)

        notes: List[str] = []
        for table in tables:
            for note in table.notes:
                if note.startswith(GB_NOTE_PREFIX):
                    continue                # 已经让大肥鱼讲了
                if note not in notes:
                    notes.append(note)
        self.note.setPlainText("\n".join(f"· {n}" for n in notes))
        self.note.setVisible(bool(notes))

    def _fill(self, table: QTableWidget, data) -> None:
        matrix = data.to_matrix()
        table.clearSpans()
        table.clear()
        table.setRowCount(len(matrix))
        table.setColumnCount(len(matrix[0]))

        bold = QFont(table.font())
        bold.setBold(True)
        head_bg = QBrush(QColor("#F3FAF9"))
        center = Qt.AlignCenter
        left = Qt.AlignLeft | Qt.AlignVCenter

        for row_index, row in enumerate(matrix):
            for col_index, text in enumerate(row):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                item.setTextAlignment(left if col_index == 1 else center)
                if row_index < HEADER_ROWS:
                    item.setFont(bold)
                    item.setBackground(head_bg)
                table.setItem(row_index, col_index, item)

        for row, col, row_span, col_span in data.spans:
            table.setSpan(row, col, row_span, col_span)

        table.setColumnWidth(0, 54)
        for col in range(2, len(matrix[0])):
            table.setColumnWidth(col, 62)
        # 适用范围列吃掉剩余宽度，避免整表被挤到横向滚动
        table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.Stretch)
        table.resizeRowsToContents()
        self._fit_height(table)
        # 布局（列宽、横向滚动条）落定后再量一次高，否则最后一行会被切掉
        QTimer.singleShot(0, self._refit)

    def _fit_height(self, table: QTableWidget) -> None:
        """把表格高度压到内容高度，滚动交给外层滚动区。"""
        if table.rowCount() == 0:
            return
        height = sum(table.rowHeight(row) for row in range(table.rowCount()))
        bar = table.horizontalScrollBar()
        if bar.isVisible():
            height += bar.sizeHint().height()
        height += 4
        table.setFixedHeight(height)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def resizeEvent(self, event) -> None:      # noqa: N802 (Qt 命名)
        super().resizeEvent(event)
        if self._fitting:
            return
        self._fitting = True
        QTimer.singleShot(0, self._refit)

    def _refit(self) -> None:
        try:
            for table in (self.table, self.lv_table):
                if table.isVisible():
                    table.resizeRowsToContents()
                    self._fit_height(table)
        finally:
            self._fitting = False

    def _clear_tables(self) -> None:
        self._tables = []
        self.table.clearSpans()
        self.table.clear()
        self.table.setRowCount(0)
        self.lv_table.clearSpans()
        self.lv_table.clear()
        self.lv_table.setRowCount(0)
        self.note.setVisible(False)

    # ------------------------------------------------------------ 复制 / 导出
    def _flash(self, text: str) -> None:
        self.msg.setText(text)
        QTimer.singleShot(2600, lambda: self.msg.setText(""))

    def _gb_note(self) -> List[str]:
        """0.4kV 表的说明（含"独立表"那句），跟着表一起导出。"""
        if self._lv_table is None:
            return []
        return list(self._lv_table.notes)

    def _copy(self, table, name: str, notes: Optional[List[str]] = None) -> None:
        if table is None:
            return
        lines = ["\t".join(row) for row in table.to_matrix()]
        if notes:
            lines.append("")
            lines.extend(f"备注：{n}" for n in notes)
        # HTML 给 Word（真表格、小四、不缩进），纯文本兜底给 Excel/记事本
        mime = QMimeData()
        mime.setHtml(table.to_html(notes=notes))
        mime.setText("\n".join(lines))
        QApplication.clipboard().setMimeData(mime)
        self._flash(f"已复制 {name}（粘到 Word 是表格）")

    def _export(self, table, name: str, default_name: str,
                notes: Optional[List[str]] = None) -> None:
        if table is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, f"导出{name}", default_name, "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                writer = csv.writer(fh)
                writer.writerows(table.to_matrix())
                if notes:
                    writer.writerow([])
                    for note in notes:
                        writer.writerow([f"备注：{note}"])
        except OSError as exc:
            self._flash(f"写文件失败：{exc}")
            return
        self._flash(f"{name} 已导出：{path}")

    # 主表
    def _copy_table(self) -> None:
        self._copy(self._main_table, "主表")

    def _copy_cad(self) -> None:
        """生成 AutoLISP 放剪贴板：CAD 命令行粘贴后画线+字（主表 + 0.4kV）。"""
        if build_cad_lisp is None:
            return
        columns = self._selected()
        if not columns:
            return
        try:
            code = build_cad_lisp(self.spin.value(), columns)
        except Exception as exc:
            self._flash(f"生成 CAD 代码失败：{exc}")
            return
        QApplication.clipboard().setText(code)
        self._flash("已复制 CAD 代码：到 CAD 命令行 Ctrl+V 回车")

    def _export_csv(self) -> None:
        self._export(self._main_table, "主表", "配电装置净距.csv")

    def _export_docx(self, table, name: str, default_name: str,
                     notes: Optional[List[str]] = None) -> None:
        if table is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, f"导出{name}", default_name, "Word 文档 (*.docx)")
        if not path:
            return
        try:
            table.to_docx(path, notes=notes)
        except OSError as exc:
            self._flash(f"写文件失败：{exc}")
            return
        self._flash(f"{name} 已导出 Word：{path}")

    def _export_word(self) -> None:
        self._export_docx(self._main_table, "主表", "配电装置净距.docx",
                          self._main_table.notes if self._main_table else None)

    # 0.4kV 单独表
    def _copy_lv(self) -> None:
        self._copy(self._lv_table, "0.4kV 表", self._gb_note())

    def _export_lv_word(self) -> None:
        self._export_docx(self._lv_table, "0.4kV 表", "0.4kV安全净距.docx",
                          self._gb_note())

    def _export_lv_csv(self) -> None:
        self._export(self._lv_table, "0.4kV 表", "0.4kV安全净距.csv",
                     self._gb_note())

