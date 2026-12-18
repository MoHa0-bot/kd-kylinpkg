# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""导入 apt 源配置对话框。"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QWidget,
)

from .. import widgets as widgets_mod
from ..logic import (
    AUTO_ARCH_LABEL,
    NO_BIND_LABEL,
    arch_label,
    arch_labels,
    arch_value,
)
from ..widgets import BaseDialog, field_label
from ... import baseline as baseline_mod
from ... import profile as profile_mod
from ...arch import detect_system_archs, parse_arch_list
from ...config import State
from ...util import KylinPkgError

_SOURCES_FILTER = "apt 源文件 (*.list *.sources);;所有文件 (*)"
_KEYRING_FILTER = "keyring (*.gpg *.asc *.key);;所有文件 (*)"
_ALL_FILTER = "所有文件 (*)"


class ProfileImportDialog(BaseDialog):
    def __init__(self, parent: Optional[QWidget], state: State):
        super().__init__(parent, "导入 apt 源配置", min_width=760)
        self.state = state
        self.result_meta: Optional[Dict[str, object]] = None

        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(8)
        form.setColumnStretch(1, 1)

        self.name_edit = QLineEdit()

        def make_path_row(row: int, label: str, on_pick) -> QLineEdit:
            form.addWidget(field_label(label), row, 0)
            edit = QLineEdit()
            button = QPushButton("选择")
            button.clicked.connect(lambda _checked=False: on_pick(edit))
            form.addWidget(edit, row, 1)
            form.addWidget(button, row, 2)
            return edit

        self.sources_file_edit = make_path_row(
            1,
            "sources.list 文件：",
            lambda edit: self._set_text(
                edit,
                widgets_mod.pick_file(
                    self, "选择源文件", _SOURCES_FILTER
                ),
            ),
        )
        self.sources_dir_edit = make_path_row(
            2,
            "sources.list.d 目录：",
            lambda edit: self._set_text(edit, widgets_mod.pick_dir(self, "选择源目录")),
        )
        self.prefs_file_edit = make_path_row(
            3,
            "preferences 文件：",
            lambda edit: self._set_text(
                edit, widgets_mod.pick_file(self, "选择 preferences 文件", _ALL_FILTER)
            ),
        )
        self.prefs_dir_edit = make_path_row(
            4,
            "preferences.d 目录：",
            lambda edit: self._set_text(
                edit, widgets_mod.pick_dir(self, "选择 preferences 目录")
            ),
        )
        self.keyring_edit = make_path_row(
            5,
            "额外 keyring：",
            lambda edit: self._set_text(
                edit, widgets_mod.pick_file(self, "选择 keyring", _KEYRING_FILTER)
            ),
        )
        self.auth_file_edit = make_path_row(
            6,
            "auth.conf 文件：",
            lambda edit: self._set_text(
                edit, widgets_mod.pick_file(self, "选择 auth.conf", _ALL_FILTER)
            ),
        )
        self.auth_dir_edit = make_path_row(
            7,
            "auth.conf.d 目录：",
            lambda edit: self._set_text(
                edit, widgets_mod.pick_dir(self, "选择 auth.conf.d 目录")
            ),
        )

        form.addWidget(field_label("名称："), 0, 0)
        form.addWidget(self.name_edit, 0, 1, 1, 2)

        try:
            default_arch = ",".join(detect_system_archs())
        except KylinPkgError:
            default_arch = ""
        arch_default = arch_label(default_arch) if default_arch else AUTO_ARCH_LABEL
        form.addWidget(field_label("目标架构："), 8, 0)
        arch_row = QHBoxLayout()
        arch_row.setSpacing(8)
        self.arch_combo = QComboBox()
        values = arch_labels(include_auto=True, extra=[default_arch])
        if arch_default not in values:
            values.append(arch_default)
        self.arch_combo.addItems(values)
        self.arch_combo.setCurrentText(arch_default)
        arch_row.addWidget(self.arch_combo, 1)
        arch_row.addWidget(widgets_mod.hint_label("自动检测：按源声明/本机"))
        form.addLayout(arch_row, 8, 1, 1, 2)

        form.addWidget(field_label("绑定 baseline："), 9, 0)
        self.bind_combo = QComboBox()
        self.bind_combo.addItem(NO_BIND_LABEL)
        for meta in baseline_mod.list_baselines(state):
            self.bind_combo.addItem(str(meta.get("name")))
        form.addWidget(self.bind_combo, 9, 1)

        options = QHBoxLayout()
        options.setSpacing(14)
        self.system_keys_check = QCheckBox("复制本机 keyring")
        self.system_keys_check.setChecked(True)
        self.auth_include_check = QCheckBox("包含 auth.conf 凭据")
        options.addWidget(self.system_keys_check)
        options.addWidget(self.auth_include_check)
        options.addStretch(1)
        form.addLayout(options, 10, 1, 1, 2)

        form.addWidget(field_label("备注："), 11, 0)
        self.note_edit = QLineEdit()
        form.addWidget(self.note_edit, 11, 1, 1, 2)

        self.main_layout.addLayout(form)

        cancel_btn = QPushButton("取消")
        self.import_button = widgets_mod.primary_button("导入")
        cancel_btn.clicked.connect(self.reject)
        self.import_button.clicked.connect(self.do_import)
        self.add_button_bar(right=(cancel_btn, self.import_button))

    @staticmethod
    def _set_text(edit: QLineEdit, text: str) -> None:
        if text:
            edit.setText(text)

    def do_import(self) -> None:
        name = self.name_edit.text().strip()
        file_path = self.sources_file_edit.text().strip()
        dir_path = self.sources_dir_edit.text().strip()
        if not file_path and not dir_path:
            widgets_mod.show_error(self, "导入失败", "请至少选择一个源文件或源目录")
            return
        try:
            arch_text = arch_value(self.arch_combo.currentText())
            archs = parse_arch_list(arch_text) if arch_text.strip() else []
            auth_file = self.auth_file_edit.text().strip()
            auth_dir = self.auth_dir_edit.text().strip()
            include_auth = bool(
                self.auth_include_check.isChecked() or auth_file or auth_dir
            )
            bind_text = self.bind_combo.currentText()
            meta = profile_mod.import_profile(
                self.state,
                name,
                sources_files=[Path(file_path)] if file_path else [],
                sources_dirs=[Path(dir_path)] if dir_path else [],
                preferences_files=[Path(self.prefs_file_edit.text())]
                if self.prefs_file_edit.text().strip()
                else [],
                preferences_dirs=[Path(self.prefs_dir_edit.text())]
                if self.prefs_dir_edit.text().strip()
                else [],
                keyrings=[Path(self.keyring_edit.text())]
                if self.keyring_edit.text().strip()
                else [],
                architectures=archs,
                baseline=None if bind_text == NO_BIND_LABEL else bind_text,
                note=self.note_edit.text().strip(),
                copy_system_keys=bool(self.system_keys_check.isChecked()),
                include_auth=include_auth,
                auth_files=[Path(auth_file)] if auth_file else [],
                auth_dirs=[Path(auth_dir)] if auth_dir else [],
            )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "导入失败", str(exc))
            return
        self.result_meta = meta
        self.accept()
