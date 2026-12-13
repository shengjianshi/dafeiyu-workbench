# -*- coding: utf-8 -*-
"""数值输入框：点进去自动全选，输入过程中不提交，回车/失焦才做校验计算。

全项目统一用这两个类，别再各自用裸 QSpinBox / QDoubleSpinBox。
"""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QDoubleSpinBox, QSpinBox, QWidget


class _SelectAllMixin:
    """获得焦点或鼠标点进来时全选当前值，便于直接覆盖输入。"""

    def _init_select_all(self) -> None:
        self.setKeyboardTracking(False)      # 打字期间不发 valueChanged

    def focusInEvent(self, event) -> None:        # noqa: N802 (Qt 命名)
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)

    def mousePressEvent(self, event) -> None:     # noqa: N802 (Qt 命名)
        super().mousePressEvent(event)
        QTimer.singleShot(0, self.selectAll)


class SelectAllSpin(_SelectAllMixin, QSpinBox):
    """整数数值框。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._init_select_all()


class SelectAllDoubleSpin(_SelectAllMixin, QDoubleSpinBox):
    """带小数/单位的数值框。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._init_select_all()
