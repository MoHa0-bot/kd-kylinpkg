# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""目标架构选择对话框。"""

from __future__ import annotations

from typing import Dict, List, Optional

from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import widgets as widgets_mod
from ..logic import ARCH_OPTIONS, AUTO_ARCH_LABEL, arch_label, arch_labels, arch_value
from ..widgets import BaseDialog, field_label
from ...arch import parse_arch_list
from ...util import KylinPkgError


class AskArchDialog(BaseDialog):
    def __init__(
        self,
        parent: Optional[QWidget],
        title: str,
        initial_value: str = "",
        allow_auto: bool = False,
    ):
        super().__init__(parent, title, min_width=420)
        self.value: Optional[str] = None
        extra = [initial_value] if initial_value else []
        values = arch_labels(include_auto=allow_auto, extra=extra)
        if initial_value:
            default = arch_label(initial_value)
        else:
            default = AUTO_ARCH_LABEL if allow_auto else values[0]
        if default not in values:
            values.append(default)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(field_label("目标架构："))
        self.combo = QComboBox()
        self.combo.addItems(values)
        self.combo.setCurrentText(default)
        self.combo.setMinimumWidth(280)
        row.addWidget(self.combo, 1)
        self.main_layout.addLayout(row)

        cancel_btn = QPushButton("取消")
        ok_btn = widgets_mod.primary_button("确定")
        cancel_btn.clicked.connect(self.reject)
        ok_btn.clicked.connect(self.do_ok)
        self.add_button_bar(right=(cancel_btn, ok_btn))
        self.combo.setFocus()

    def do_ok(self) -> None:
        self.value = arch_value(self.combo.currentText())
        self.accept()


class ArchsPickerDialog(BaseDialog):
    def __init__(
        self, parent: Optional[QWidget], initial_text: str = ""
    ):
        super().__init__(parent, "选择目标架构", min_width=460)
        self.value: Optional[str] = None
        try:
            current = set(parse_arch_list(initial_text))
        except KylinPkgError:
            current = set()
        known = [arch for arch, _label in ARCH_OPTIONS]
        extra = [arch for arch in sorted(current) if arch not in known]

        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        grid.addWidget(field_label("勾选目标架构（至少一个）："), 0, 0, 1, 3)
        self._checks: Dict[str, QCheckBox] = {}
        for index, arch in enumerate(known + extra):
            check = QCheckBox(arch)
            check.setChecked(arch in current)
            self._checks[arch] = check
            grid.addWidget(check, 1 + index // 3, index % 3)
        self.main_layout.addWidget(body)

        custom_row = QVBoxLayout()
        custom_row.setSpacing(6)
        custom_row.addWidget(field_label("其它架构（逗号分隔，可空）："))
        self.custom_edit = QLineEdit(
            ",".join(arch for arch in sorted(current) if arch not in known)
        )
        self.custom_edit.setPlaceholderText("例如 sw64")
        custom_row.addWidget(self.custom_edit)
        self.main_layout.addLayout(custom_row)

        cancel_btn = QPushButton("取消")
        ok_btn = widgets_mod.primary_button("确定")
        cancel_btn.clicked.connect(self.reject)
        ok_btn.clicked.connect(self.do_ok)
        self.add_button_bar(right=(cancel_btn, ok_btn))

    def do_ok(self) -> None:
        picked: List[str] = [
            arch for arch, check in self._checks.items() if check.isChecked()
        ]
        try:
            custom = parse_arch_list(self.custom_edit.text())
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "架构不合法", str(exc))
            return
        for arch in custom:
            if arch not in picked:
                picked.append(arch)
        if not picked:
            widgets_mod.show_error(self, "架构为空", "至少选择一个目标架构。")
            return
        self.value = ",".join(picked)
        self.accept()


def ask_arch(
    parent: Optional[QWidget],
    title: str,
    initial_value: str = "",
    allow_auto: bool = False,
) -> Optional[str]:
    dialog = AskArchDialog(parent, title, initial_value=initial_value, allow_auto=allow_auto)
    if dialog.exec_() == dialog.Accepted:
        return dialog.value
    return None


def pick_archs(parent: Optional[QWidget], initial_text: str) -> Optional[str]:
    dialog = ArchsPickerDialog(parent, initial_text)
    if dialog.exec_() == dialog.Accepted:
        return dialog.value
    return None
