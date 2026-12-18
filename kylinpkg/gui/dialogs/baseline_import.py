# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""导入 dpkg status 基线对话框。"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from PyQt5.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QWidget,
)

from .. import widgets as widgets_mod
from ..widgets import BaseDialog, field_label
from ... import baseline as baseline_mod
from ...config import State
from ...util import KylinPkgError

_ALL_FILTER = "所有文件 (*)"


class BaselineImportDialog(BaseDialog):
    def __init__(self, parent: Optional[QWidget], state: State):
        super().__init__(parent, "导入 dpkg status 基线", min_width=680)
        self.state = state
        self.result_meta: Optional[Dict[str, object]] = None

        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(8)
        form.setColumnStretch(1, 1)

        form.addWidget(field_label("名称："), 0, 0)
        self.name_edit = QLineEdit()
        form.addWidget(self.name_edit, 0, 1, 1, 2)

        form.addWidget(field_label("来源："), 1, 0)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(12)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        for text, value in (
            ("status 文件", "file"),
            ("本机 /var/lib/dpkg/status", "system"),
            ("rootfs 目录", "rootfs"),
            ("空基线（全量闭包）", "empty"),
        ):
            radio = QRadioButton(text)
            radio.setProperty("mode", value)
            self.mode_group.addButton(radio)
            self.mode_buttons[value] = radio
            mode_row.addWidget(radio)
        mode_row.addStretch(1)
        self.mode_buttons["file"].setChecked(True)
        form.addLayout(mode_row, 1, 1, 1, 2)

        form.addWidget(field_label("status 文件："), 2, 0)
        self.file_edit = QLineEdit()
        file_btn = QPushButton("选择")
        file_btn.clicked.connect(lambda: self._pick_file())
        form.addWidget(self.file_edit, 2, 1)
        form.addWidget(file_btn, 2, 2)

        form.addWidget(field_label("rootfs 目录："), 3, 0)
        self.rootfs_edit = QLineEdit()
        rootfs_btn = QPushButton("选择")
        rootfs_btn.clicked.connect(lambda: self._pick_dir())
        form.addWidget(self.rootfs_edit, 3, 1)
        form.addWidget(rootfs_btn, 3, 2)

        form.addWidget(field_label("备注："), 4, 0)
        self.note_edit = QLineEdit()
        form.addWidget(self.note_edit, 4, 1, 1, 2)

        self.main_layout.addLayout(form)

        for radio in self.mode_buttons.values():
            radio.toggled.connect(self._update_mode)
        self._update_mode()

        cancel_btn = QPushButton("取消")
        self.import_button = widgets_mod.primary_button("导入")
        cancel_btn.clicked.connect(self.reject)
        self.import_button.clicked.connect(self.do_import)
        self.add_button_bar(right=(cancel_btn, self.import_button))

    def current_mode(self) -> str:
        for value, radio in self.mode_buttons.items():
            if radio.isChecked():
                return value
        return "file"

    def _update_mode(self, *_args) -> None:
        mode = self.current_mode()
        self.file_edit.setEnabled(mode == "file")
        self.rootfs_edit.setEnabled(mode == "rootfs")

    def _pick_file(self) -> None:
        chosen = widgets_mod.pick_file(self, "选择 dpkg status", _ALL_FILTER)
        if chosen:
            self.file_edit.setText(chosen)

    def _pick_dir(self) -> None:
        chosen = widgets_mod.pick_dir(self, "选择 rootfs 根目录")
        if chosen:
            self.rootfs_edit.setText(chosen)

    def do_import(self) -> None:
        name = self.name_edit.text().strip()
        mode = self.current_mode()
        note = self.note_edit.text().strip()
        try:
            if mode == "file":
                path = self.file_edit.text().strip()
                if not path:
                    widgets_mod.show_error(self, "导入失败", "请选择 status 文件")
                    return
                meta = baseline_mod.import_baseline(
                    self.state, name, status_file=Path(path), note=note
                )
            elif mode == "system":
                meta = baseline_mod.import_baseline(
                    self.state, name, from_system=True, note=note
                )
            elif mode == "rootfs":
                path = self.rootfs_edit.text().strip()
                if not path:
                    widgets_mod.show_error(self, "导入失败", "请选择 rootfs 目录")
                    return
                meta = baseline_mod.import_baseline(
                    self.state, name, from_rootfs=Path(path), note=note
                )
            else:
                meta = baseline_mod.import_baseline(
                    self.state, name, empty=True, note=note
                )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "导入失败", str(exc))
            return
        self.result_meta = meta
        self.accept()
