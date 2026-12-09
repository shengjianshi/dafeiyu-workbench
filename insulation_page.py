# -*- coding: utf-8 -*-
"""「设备绝缘水平 · 海拔修正」页面（大肥鱼工作台的一个模块）。

对外只暴露 InsulationPage：

    page = InsulationPage()
    page.closed.connect(main_window.close_module)

界面：顶部选海拔段，左侧多选电压等级，右侧按「两列表格卡片」出表
（从左往右、从上往下，电压等级从高到低）。
每张表上方有自己的「复制」按钮；「导出 Word」把当前所有表写进一个文档。

数据来自 Q/GDW 13001-2025：内绝缘取表 3/4/5 额定值，外绝缘取附录 D。
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from PyQt6.QtCore import QMimeData, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetrics
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
    QMenu, QPushButton, QScrollArea, QSizePolicy, QSpacerItem, QTableWidget,
    QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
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

# 常用电压、其他电压（主人 1920×1080 单一工况，按实际常用度分）
MAIN_VOLTAGES = ["10", "35", "66", "110", "330", "750"]
OTHER_VOLTAGES = ["6", "20", "220", "500", "1000"]
DEFAULT_VOLTAGE = "110"
DEFAULT_BAND = "base"
COLUMNS = 2                     # 右侧两列

# 6 类设备列（「高压电器」是「开关设备 + 互感器」的合并列）
COLUMN_CHOICES = [
    ("变压器", "变压器"),
    ("高压电器", "高压电器（开关+互感器）"),
    ("开关设备", "开关设备"),
    ("互感器", "互感器"),
    ("避雷器", "避雷器"),
    ("支柱绝缘子（湿）", "支柱绝缘子（湿）"),
]
DEFAULT_COLUMN_KEYS = {"变压器", "高压电器", "避雷器", "支柱绝缘子（湿）"}


# ---------------------------------------------------------------------------
# 最小 docx 生成（纯标准库：zipfile + OOXML，不依赖 python-docx）
# ---------------------------------------------------------------------------
def _xml_escape(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _run_props(bold: bool = False, size: int = 24) -> str:
    """小四（12pt = sz 24）：西文 Times New Roman，中文宋体。"""
    return (f'<w:rPr><w:rFonts w:ascii="Times New Roman" '
            f'w:hAnsi="Times New Roman" w:eastAsia="宋体"/>'
            f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
            f'{"<w:b/>" if bold else ""}</w:rPr>')


def _docx_paragraph(text: str, bold: bool = False, size: int = 24) -> str:
    run = (f'<w:r>{_run_props(bold, size)}<w:t xml:space="preserve">'
           f'{_xml_escape(text)}</w:t></w:r>')
    return f'<w:p><w:pPr><w:jc w:val="center"/></w:pPr>{run}</w:p>'


def _docx_cell(text: str, width: int = 1200, vmerge: Optional[str] = None) -> str:
    merge = ""
    if vmerge == "restart":
        merge = '<w:vMerge w:val="restart"/>'
    elif vmerge == "continue":
        merge = "<w:vMerge/>"
    run = (f'<w:r>{_run_props()}<w:t xml:space="preserve">'
           f'{_xml_escape(text)}</w:t></w:r>')
    return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>'
            f'<w:vAlign w:val="center"/>{merge}</w:tcPr>'
            f'<w:p><w:pPr><w:jc w:val="center"/></w:pPr>{run}</w:p></w:tc>')


def _docx_table(matrix: Sequence[Sequence[str]]) -> str:
    """matrix 第一行是表头；第 0 列按两行合并（电压类型）。"""
    borders = "".join(
        f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
    # A4 正文宽约 9638 twips，按列数均分
    ncols = len(matrix[0])
    col_w = max(900, 9638 // ncols)
    grid = "".join(f'<w:gridCol w:w="{col_w}"/>' for _ in range(ncols))
    parts = [f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
             f'<w:tblBorders>{borders}</w:tblBorders>'
             f'<w:jc w:val="center"/></w:tblPr>'
             f'<w:tblGrid>{grid}</w:tblGrid>']

    rows = list(matrix)
    row = 0
    while row < len(rows):
        cells = []
        if row == 0:
            cells = [_docx_cell(text, width=col_w) for text in rows[0]]
        else:
            # 第 0 列：每两行合并（内绝缘 / 外绝缘）
            is_first_of_pair = (row - 1) % 2 == 0
            cells.append(_docx_cell(rows[row][0], width=col_w,
                                    vmerge="restart" if is_first_of_pair
                                    else "continue"))
            cells.extend(_docx_cell(text, width=col_w) for text in rows[row][1:])
        parts.append("<w:tr>" + "".join(cells) + "</w:tr>")
        row += 1
    parts.append("</w:tbl>")
    return "".join(parts)


def build_docx(tables: Sequence[Tuple[str, Sequence[Sequence[str]]]],
               path: str) -> None:
    """把若干张表写成 docx。tables = [(标题, matrix), ...]。"""
    body: List[str] = []
    for index, (title, matrix) in enumerate(tables, start=1):
        body.append(f'<w:p><w:pPr><w:spacing w:before="240" w:after="120"/>'
                    f'<w:jc w:val="center"/></w:pPr>'
                    f'<w:r>{_run_props(True)}'
                    f'<w:t xml:space="preserve">表 {index}  {_xml_escape(title)}'
                    f'</w:t></w:r></w:p>')
        body.append(_docx_table(matrix))
        body.append('<w:p><w:pPr><w:spacing w:after="160"/></w:pPr></w:p>')

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body>'
        + "".join(body)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
          '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" '
          'w:left="1134"/></w:sectPr>'
          '</w:body></w:document>')

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
        'content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-'
        'package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>')

    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
        'relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        '</Relationships>')

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)


class _VoltageList(QListWidget):
    """整行任意位置点击都能勾选。"""

    def mousePressEvent(self, event) -> None:      # noqa: N802 (Qt 命名)
        if event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.position().toPoint())
            if item is not None and item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                item.setCheckState(
                    Qt.CheckState.Unchecked
                    if item.checkState() == Qt.CheckState.Checked
                    else Qt.CheckState.Checked)
                event.accept()
                return
        super().mousePressEvent(event)


class InsulationPage(QWidget):
    closed = pyqtSignal()
    spoke = pyqtSignal(str)
    working = pyqtSignal()          # 开始重算（桌宠「思考」）
    computed = pyqtSignal(int)      # 出表成功，参数是表数量
    failed = pyqtSignal(str)        # 真算不出来的错误

    PAGE_QSS = """
QLabel#panelTitle { font-size: 15pt; }
QLabel#panelSub { font-size: 11pt; }
QLabel#bandHint { font-size: 10pt; color: #B4746F; }
QLabel#tableCaption { font-size: 11pt; font-weight: 600; color: #1B3A38; }
QPushButton#backBtn { font-size: 11pt; }
QPushButton#toolBtn { font-size: 11pt; }
QPushButton#copyBtn {
    font-size: 9.5pt; background: #F7FBFA; border: 1px solid #D3E7E5;
    border-radius: 8px; color: #477C79; padding: 0 10px;
}
QPushButton#copyBtn:hover { background: #EAF6F4; border-color: #7FC9C5; color: #1B3A38; }
QPushButton#copyBtn:pressed { background: #DFF1EE; }
QToolButton#colBtn {
    font-size: 11pt; background: #F7FBFA; border: 1px solid #D3E7E5;
    border-radius: 8px; color: #477C79; padding: 3px 14px;
}
QToolButton#colBtn:hover { background: #EAF6F4; border-color: #7FC9C5; color: #1B3A38; }
QToolButton#colBtn::menu-indicator { image: none; }
QMenu {
    background: #FFFFFF; border: 1px solid #CFE3DF; border-radius: 8px;
    padding: 4px; color: #1B3A38; font-size: 11pt;
}
QMenu::item { padding: 5px 26px 5px 10px; border-radius: 6px; }
QMenu::item:selected { background: #DCEFEC; }
QMenu::indicator { width: 14px; height: 14px; }
QComboBox#bandCombo {
    font-family: "SimHei"; font-size: 12.5pt; background: #FFFFFF;
    border: 1px solid #D3E7E5; border-radius: 9px; padding: 3px 8px;
    color: #1B3A38;
}
QComboBox#bandCombo:hover { border-color: #7FC9C5; }
QComboBox#bandCombo::drop-down { border: none; width: 18px; }
QComboBox#bandCombo QAbstractItemView {
    background: #FFFFFF; border: 1px solid #CFE3DF;
    selection-background-color: #DCEFEC; selection-color: #1B3A38;
    outline: none; font-family: "SimHei"; font-size: 12.5pt;
}
QComboBox#bandCombo QAbstractItemView::item {
    min-height: 30px; padding: 2px 6px;
}
QComboBox#bandCombo QAbstractItemView::item:selected {
    background: #DCEFEC; color: #1B3A38; border: none;
}
QListWidget#voltList {
    font-size: 11pt; background: #FFFFFF; border: 1px solid #D3E7E5;
    border-radius: 10px; padding: 6px; color: #1B3A38;
}
QListWidget#voltList::item { padding: 6px 4px; }
QListWidget#voltList::item:hover { background: #F1F9F8; }
QTableWidget#levelTable {
    font-size: 10.5pt; background: #FFFFFF;
    border: none; gridline-color: transparent; color: #1B3A38;
    alternate-background-color: #F2FAF9;
}
QHeaderView::section {
    font-family: "Microsoft YaHei UI"; font-size: 9.5pt;
    background: #EAF4F3; border: none; padding: 5px; color: #32625F;
}
QFrame#tblWrap {
    border: none; background: transparent;
}
QHeaderView::section:first { border: none; }
QFrame#insCard {
    background: #FFFFFF; border: 2px solid #B7D6D1; border-radius: 12px;
}
QWidget#insulationPage { background: #F7FBFA; }
QScrollArea#tableScroll { background: transparent; border: none; }
"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("insulationPage")
        self._results = []
        self._build()
        self.setStyleSheet(self.PAGE_QSS.replace("Microsoft YaHei UI", _UI_FONT))
        if _IMPORT_ERROR:
            self.failed.emit(f"绝缘水平模块加载失败：{_IMPORT_ERROR}")
            for widget in (self.list, self.band_combo):
                widget.setEnabled(False)
        else:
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
        if bands is not None:
            for key in bands():
                self.band_combo.addItem(band_label(key), key)
        # 字号放大 2 号（12.5pt），宽度按最长项算，保证文字不被遮挡
        band_font = QFont("SimHei")
        band_font.setPointSizeF(12.5)
        metrics = QFontMetrics(band_font)
        widest = max(metrics.horizontalAdvance(band_label(k))
                     for k in (bands() if bands is not None else ["base"]))
        combo_width = widest + 46          # 左右内边距 + 下拉箭头
        self.band_combo.setFixedWidth(combo_width)
        self.band_combo.view().setFont(band_font)
        self.band_combo.view().setMinimumWidth(combo_width)
        self.band_combo.currentIndexChanged.connect(self._on_band_changed)

        # 1000＜H≤1500 的提示直接写在选海拔的右边
        self.band_hint = QLabel("")
        self.band_hint.setObjectName("bandHint")
        self.band_hint.setVisible(False)

        # 「列」按钮：6 类设备可勾选，勾了哪类表里才出现哪列
        self.col_btn = QToolButton()
        self.col_btn.setObjectName("colBtn")
        self.col_btn.setText("列")
        self.col_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.col_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.col_menu = QMenu(self.col_btn)
        self._col_actions = {}
        self._col_mute = False
        for key, label in COLUMN_CHOICES:
            action = self.col_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(key in DEFAULT_COLUMN_KEYS)
            action.toggled.connect(
                lambda checked, k=key: self._on_col_toggled(k, checked))
            self._col_actions[key] = action
        self.col_btn.setMenu(self.col_menu)

        self.msg = QLabel("")
        self.msg.setObjectName("panelSub")
        self.msg.setMaximumWidth(260)
        self.word_btn = self._tool("导出 Word", self._export_word)

        tools.addWidget(band_title)
        tools.addWidget(self.band_combo)
        tools.addWidget(self.col_btn)
        tools.addWidget(self.band_hint)
        tools.addStretch(1)
        tools.addWidget(self.msg)
        tools.addWidget(self.word_btn)
        root.addLayout(tools)

        body = QHBoxLayout()
        body.setSpacing(12)

        self.list = _VoltageList()
        self.list.setObjectName("voltList")
        self.list.setFixedWidth(118)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.list.itemChanged.connect(self._on_item_changed)
        self._populate()
        body.addWidget(self.list)

        self.grid_host = QWidget()
        self.grid_host.setObjectName("gridHost")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(14)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("tableScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(self.grid_host)
        self.scroll.viewport().setStyleSheet("background: transparent;")

        right_col = QVBoxLayout()
        right_col.setSpacing(8)
        right_col.addWidget(self.scroll, 1)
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
        self._loading = True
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
                item.setFlags(Qt.ItemFlag.ItemIsEnabled
                              | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked
                                   if voltage == DEFAULT_VOLTAGE
                                   else Qt.CheckState.Unchecked)
                self.list.addItem(item)
        self._loading = False

    def _selected(self) -> List[str]:
        out: List[str] = []
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                out.append(item.data(Qt.ItemDataRole.UserRole))
        # 电压从高到低
        return sorted(set(out), key=lambda v: -float(v))

    def _current_band(self) -> str:
        return self.band_combo.currentData() or DEFAULT_BAND

    # ------------------------------------------------------------ 交互
    def _on_item_changed(self, _item) -> None:
        if not getattr(self, "_loading", False):
            self._rebuild()

    def _on_col_toggled(self, key: str, checked: bool) -> None:
        if self._col_mute:
            return
        # 「高压电器」与「开关设备 / 互感器」互斥，避免两套列同时出现
        self._col_mute = True
        if checked and key == "高压电器":
            self._col_actions["开关设备"].setChecked(False)
            self._col_actions["互感器"].setChecked(False)
        elif checked and key in ("开关设备", "互感器"):
            self._col_actions["高压电器"].setChecked(False)
        self._col_mute = False
        self._rebuild()

    def _selected_columns(self) -> List[str]:
        out: List[str] = []
        if self._col_actions["变压器"].isChecked():
            out.append("变压器")
        if self._col_actions["高压电器"].isChecked():
            out.append("高压电器")
        else:
            if self._col_actions["开关设备"].isChecked():
                out.append("开关设备")
            if self._col_actions["互感器"].isChecked():
                out.append("互感器")
        if self._col_actions["避雷器"].isChecked():
            out.append("避雷器")
        if self._col_actions["支柱绝缘子（湿）"].isChecked():
            out.append("支柱绝缘子（湿）")
        return out

    def _on_band_changed(self, _index: int = 0) -> None:
        self._update_hint()
        self._rebuild()

    def _update_hint(self) -> None:
        band = self._current_band()
        if band == "1000-1500":
            self.band_hint.setText(
                "4.1 条：1000～2000m 宜统一按 2000m 选取，本段仅供试验电压参考")
            self.band_hint.setVisible(True)
        else:
            self.band_hint.setVisible(False)

    # ------------------------------------------------------------ 计算
    def _rebuild(self) -> None:
        if compute_levels is None:
            return
        voltages = self._selected()
        self.working.emit()
        self._clear_grid()
        self._results = []

        if not voltages:
            self.spoke.emit("左边至少勾一个电压等级。")
            return

        band = self._current_band()
        columns = self._selected_columns()
        if not columns:
            self.spoke.emit("至少勾选一列设备。")
            return
        results = []
        for voltage in voltages:
            try:
                results.append(compute_levels(voltage, band, columns=columns))
            except ValueError as exc:
                self.failed.emit(str(exc))
                continue

        self._results = results
        for index, result in enumerate(results):
            card = self._make_card(result)
            # 顶部对齐：否则卡片高度固定后会被单元格垂直居中，上方空一大截
            self.grid.addWidget(card, index // COLUMNS, index % COLUMNS,
                                Qt.AlignmentFlag.AlignTop)

        # 底部弹性占位：不加的话 QScrollArea 会把网格纵向撑满、行高均分
        rows = (len(results) + COLUMNS - 1) // COLUMNS
        self.grid.addItem(
            QSpacerItem(10, 10, QSizePolicy.Policy.Minimum,
                        QSizePolicy.Policy.Expanding),
            rows, 0, 1, COLUMNS)

        if results:
            self.computed.emit(len(results))

    def _make_card(self, result) -> QWidget:
        card = QFrame()
        card.setObjectName("insCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.setContentsMargins(0, 0, 0, 0)
        title = QLabel(f"{result.voltage_kv}kV（Um={result.um_kv:g}kV）")
        title.setObjectName("tableCaption")
        copy = QPushButton("复制表")
        copy.setObjectName("copyBtn")
        copy.setFixedHeight(28)
        copy.setCursor(Qt.CursorShape.PointingHandCursor)
        copy.clicked.connect(lambda _=False, r=result: self._copy(r))
        head.addWidget(title, 1)
        head.addWidget(copy)
        head_widget = QWidget()
        head_widget.setLayout(head)
        head_widget.setFixedHeight(32)
        lay.addWidget(head_widget)

        table = self._make_table()
        table_height = self._fill(table, result)
        # 表格外面套一层黑框：外框四边整体绘制，不会再出现"左上角缺一段、
        # 左下角多一截"这种表格自身边框和 header/item 打架的问题
        wrap = QFrame()
        wrap.setObjectName("tblWrap")
        wrap_lay = QVBoxLayout(wrap)
        wrap_lay.setContentsMargins(0, 0, 0, 0)
        wrap_lay.setSpacing(0)
        wrap_lay.addWidget(table)
        lay.addWidget(wrap)
        # 卡片高度钉死，否则 QGridLayout 会把卡片拉高，
        # QVBoxLayout 把多出来的高度摊到标题和表格之间
        margins = lay.contentsMargins()
        card.setFixedHeight(margins.top() + head_widget.height() + lay.spacing()
                            + table_height + 2 + margins.bottom())
        return card

    def _make_table(self) -> QTableWidget:
        table = QTableWidget()
        table.setObjectName("levelTable")
        table.setFrameShape(QFrame.Shape.NoFrame)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setVisible(True)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setWordWrap(False)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        # 高度钉死，宽度必须跟着卡片走，否则 Stretch 列不会重算、表格右半边空着
        table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        # 列宽已经自适应铺满，滚动条只会留一条难看的槽
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # 去掉焦点框，否则合并单元格左上角会冒一个小黑点
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return table

    def _fill(self, table: QTableWidget, result) -> int:
        matrix = result.matrix()
        table.clear()
        table.clearSpans()
        table.setRowCount(len(matrix) - 1)
        table.setColumnCount(len(matrix[0]))
        table.setHorizontalHeaderLabels(matrix[0])

        center = Qt.AlignmentFlag.AlignCenter
        stripe = QBrush(QColor("#F2FAF9"))
        for row, values in enumerate(matrix[1:]):
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setTextAlignment(center)
                # QSS 的 alternate-background-color 在 QTableWidget 上不生效，
                # 直接给奇数行刷底色，隔行染色才真正出现
                if row % 2 == 1:
                    item.setBackground(stripe)
                table.setItem(row, col, item)

        # 电压类型列：每两行（内绝缘 / 外绝缘）合并
        row = 0
        while row + 1 < table.rowCount():
            table.setSpan(row, 0, 2, 1)
            row += 2

        header = table.horizontalHeader()
        # 行头固定，"支柱绝缘子（湿）"最后一列固定够宽（表头 8 个字），
        # 中间数值列均分剩余：7 列时如果全部 Stretch，最后一列会被压到 66px，表头字被裁
        last = len(matrix[0]) - 1
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        table.setColumnWidth(0, 78)
        table.setColumnWidth(1, 78)
        header.setSectionResizeMode(last, QHeaderView.ResizeMode.Fixed)
        table.setColumnWidth(last, 124)
        for col in range(2, last):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)
        header.setStretchLastSection(False)
        # 行高按内容自适应（约 23px，紧凑），再留 12px 余量：
        # Qt 的 viewport 会比表格矮几个像素，算得太紧就会溢出、能上下滚
        table.resizeRowsToContents()
        height = table.horizontalHeader().sizeHint().height()
        height += sum(table.rowHeight(r) for r in range(table.rowCount())) + 12
        height += 2
        table.setFixedHeight(height)
        return height

    def _clear_grid(self) -> None:
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # deleteLater() 是延迟删除，不先断开父子关系的话，
                # 下一次重建时旧卡片还挂在界面上，会叠成一团
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    # ------------------------------------------------------------ 复制 / 导出
    def _flash(self, text: str) -> None:
        self.msg.setText(text)
        QTimer.singleShot(2600, lambda: self.msg.setText(""))

    def _copy(self, result) -> None:
        matrix = result.matrix()
        lines = ["\t".join(row) for row in matrix]
        mime = QMimeData()
        mime.setHtml(self._to_html(matrix))
        mime.setText("\n".join(lines))
        QApplication.clipboard().setMimeData(mime)
        self._flash(f"已复制 {result.voltage_kv}kV 表")

    def _to_html(self, matrix) -> str:
        def esc(text: str) -> str:
            return (str(text).replace("&", "&amp;").replace("<", "&lt;")
                    .replace(">", "&gt;"))

        cells = "".join(
            "<tr>" + "".join(
                f'<td style="border:1px solid #000;padding:3px;text-align:center;">'
                f'{esc(c)}</td>' for c in row) + "</tr>"
            for row in matrix)
        return ('<table cellspacing="0" cellpadding="3" style="border-collapse:'
                'collapse;">' + cells + "</table>")

    def _export_word(self) -> None:
        if not self._results:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Word", "设备绝缘水平.docx", "Word 文档 (*.docx)")
        if not path:
            return
        try:
            build_docx([(r.title, r.matrix()) for r in self._results], path)
        except OSError as exc:
            self._flash(f"写文件失败：{exc}")
            return
        self._flash(f"已导出 Word：{path}")
