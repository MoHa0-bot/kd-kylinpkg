# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""可复用的 PyQt5 组件与对话框小工具。"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from PyQt5.QtCore import QItemSelectionModel, Qt
from PyQt5.QtGui import QClipboard
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .logic import user_pick_dir


class Card(QFrame):
    """浅色卡片容器：可选标题 + 右侧操作区 + 内容区。"""

    def __init__(self, title: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 8, 12, 10)
        outer.setSpacing(8)
        self.header_layout: Optional[QHBoxLayout] = None
        self.title_label: Optional[QLabel] = None
        if title:
            header = QHBoxLayout()
            header.setSpacing(6)
            self.title_label = QLabel(title)
            self.title_label.setObjectName("CardTitle")
            header.addWidget(self.title_label)
            header.addStretch(1)
            outer.addLayout(header)
            self.header_layout = header
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(8)
        outer.addLayout(self.body, 1)

    def add_widget(self, widget: QWidget, stretch: int = 0) -> None:
        self.body.addWidget(widget, stretch)

    def add_layout(self, layout, stretch: int = 0) -> None:
        self.body.addLayout(layout, stretch)


class SearchBox(QLineEdit):
    def __init__(self, placeholder: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.setMinimumHeight(30)


class DataTable(QTableWidget):
    """带稳定行 ID 的只读表格：刷新后可按 ID 恢复选中，过滤/搜索更方便。"""

    def __init__(
        self,
        columns: Sequence[Tuple[str, int, bool]],
        parent: Optional[QWidget] = None,
        multi_select: bool = False,
    ):
        super().__init__(parent)
        self._columns = list(columns)
        self._id_by_row: List[str] = []
        self.suppress = False

        self.setColumnCount(len(self._columns))
        self.setHorizontalHeaderLabels([label for label, _width, _stretch in self._columns])
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(28)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(
            QAbstractItemView.ExtendedSelection if multi_select else QAbstractItemView.SingleSelection
        )
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setStretchLastSection(False)
        for index, (_label, width, stretch) in enumerate(self._columns):
            if stretch:
                header.setSectionResizeMode(index, QHeaderView.Stretch)
            else:
                header.setSectionResizeMode(index, QHeaderView.Interactive)
                self.setColumnWidth(index, width)

    def set_rows(self, rows: Sequence[Tuple[str, Sequence[object]]]) -> None:
        self.suppress = True
        try:
            self.clearSelection()
            self.setRowCount(0)
            self.setRowCount(len(rows))
            self._id_by_row = []
            for row_index, (row_id, values) in enumerate(rows):
                self._id_by_row.append(str(row_id))
                for col_index, value in enumerate(values):
                    text = "" if value is None else str(value)
                    item = QTableWidgetItem(text)
                    item.setToolTip(text)
                    self.setItem(row_index, col_index, item)
        finally:
            self.suppress = False

    def rows(self) -> List[str]:
        return list(self._id_by_row)

    def row_count(self) -> int:
        return len(self._id_by_row)

    def _row_of(self, row_id: str) -> Optional[int]:
        try:
            return self._id_by_row.index(str(row_id))
        except ValueError:
            return None

    def select_id(self, row_id: str, scroll: bool = True, additive: bool = False) -> bool:
        row = self._row_of(row_id)
        if row is None:
            return False
        if additive:
            index = self.model().index(row, 0)
            self.selectionModel().select(
                index,
                QItemSelectionModel.Select | QItemSelectionModel.Rows,
            )
        else:
            self.selectRow(row)
            self.setCurrentCell(row, 0)
        if scroll and self.item(row, 0) is not None:
            self.scrollToItem(self.item(row, 0), QAbstractItemView.PositionAtCenter)
        return True

    def clear_selection(self) -> None:
        self.suppress = True
        try:
            self.clearSelection()
            self.setCurrentCell(-1, -1)
        finally:
            self.suppress = False

    def selected_ids(self) -> List[str]:
        result: List[str] = []
        for index in self.selectionModel().selectedRows():
            row = index.row()
            if 0 <= row < len(self._id_by_row):
                result.append(self._id_by_row[row])
        if not result:
            row = self.currentRow()
            if 0 <= row < len(self._id_by_row) and self.selectionModel().isRowSelected(row, self.rootIndex()):
                result.append(self._id_by_row[row])
        return result

    def selected_id(self) -> Optional[str]:
        ids = self.selected_ids()
        return ids[0] if ids else None

    def cell_text(self, row: int, col: int) -> str:
        item = self.item(row, col)
        return item.text() if item is not None else ""


class LogView(QPlainTextEdit):
    def __init__(self, parent: Optional[QWidget] = None, max_blocks: int = 4000):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setMaximumBlockCount(max_blocks)
        self.setFont(theme.mono_font())
        self.setMinimumHeight(120)

    def append_log(self, text: str) -> None:
        if not text:
            return
        self.appendPlainText(str(text).rstrip())
        scrollbar = self.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def clear_log(self) -> None:
        self.clear()


class BaseDialog(QDialog):
    """统一风格的对话框基类：标准边距、无问号按钮、模态。"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        title: str = "",
        min_width: int = 0,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setModal(True)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 14, 16, 14)
        self.main_layout.setSpacing(10)
        if min_width:
            self.setMinimumWidth(min_width)
        icon = theme.build_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)

    def add_button_bar(self, left: Sequence[QWidget] = (), right: Sequence[QWidget] = ()) -> QHBoxLayout:
        row = button_row(left, right)
        self.main_layout.addLayout(row)
        return row


def button_row(
    left: Sequence[QWidget] = (), right: Sequence[QWidget] = ()
) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(8)
    for widget in left:
        row.addWidget(widget)
    row.addStretch(1)
    for widget in right:
        row.addWidget(widget)
    return row


def hint_label(text: str, wrap: bool = False) -> QLabel:
    label = QLabel(text)
    label.setObjectName("HintLabel")
    label.setWordWrap(wrap)
    return label


def field_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("FieldLabel")
    return label


def primary_button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("primaryButton")
    return button


def danger_button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("dangerButton")
    return button


def mono_text_edit(parent: Optional[QWidget] = None, read_only: bool = True) -> QPlainTextEdit:
    view = QPlainTextEdit(parent)
    view.setReadOnly(read_only)
    view.setLineWrapMode(QPlainTextEdit.NoWrap)
    view.setFont(theme.mono_font())
    view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    return view


# ------------------------------------------------------------------ 消息框
def show_info(parent: Optional[QWidget], title: str, text: str) -> None:
    QMessageBox.information(parent, title, text)


def show_warning(parent: Optional[QWidget], title: str, text: str) -> None:
    QMessageBox.warning(parent, title, text)


def show_error(parent: Optional[QWidget], title: str, text: str) -> None:
    QMessageBox.critical(parent, title, text)


def ask_yes_no(parent: Optional[QWidget], title: str, text: str) -> bool:
    result = QMessageBox.question(
        parent, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
    )
    return result == QMessageBox.Yes


# ------------------------------------------------------------- 文件对话框
def pick_file(
    parent: Optional[QWidget],
    title: str,
    filter_str: str = "所有文件 (*)",
    initialdir: Optional[Path] = None,
) -> str:
    start = str(initialdir) if initialdir is not None else ""
    path, _selected = QFileDialog.getOpenFileName(parent, title, start, filter_str)
    return path or ""


def pick_dir(
    parent: Optional[QWidget],
    title: str,
    initialdir: Optional[Path] = None,
) -> str:
    start = str(initialdir) if initialdir is not None else str(user_pick_dir())
    return QFileDialog.getExistingDirectory(parent, title, start) or ""


def save_file(
    parent: Optional[QWidget],
    title: str,
    initialfile: str = "",
    defaultextension: str = "",
    filter_str: str = "所有文件 (*)",
    initialdir: Optional[Path] = None,
) -> str:
    start = str(initialdir) if initialdir is not None else ""
    if start:
        path = str(Path(start) / initialfile) if initialfile else start
    else:
        path = initialfile
    chosen, _selected = QFileDialog.getSaveFileName(
        parent, title, path, filter_str
    )
    if not chosen:
        return ""
    if defaultextension and not Path(chosen).suffix:
        chosen += defaultextension
    return chosen


# ---------------------------------------------------------------- 剪贴板
def copy_text(content: str) -> None:
    """写入剪贴板，同时占用 X11 PRIMARY 选区（终端中键可直接粘贴）。"""
    clipboard = QApplication.clipboard()
    if clipboard is None:
        return
    text = str(content)
    try:
        clipboard.setText(text)
    except Exception:
        pass
    if QApplication.platformName() == "xcb":
        try:
            clipboard.setText(text, QClipboard.Selection)
        except Exception:
            pass


def clipboard_text() -> str:
    clipboard = QApplication.clipboard()
    if clipboard is None:
        return ""
    try:
        return clipboard.text() or ""
    except Exception:
        return ""
