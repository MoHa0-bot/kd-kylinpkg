# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""从内置预设创建 apt 源配置对话框。"""

from __future__ import annotations

from typing import Dict, Optional

from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QLineEdit,
    QPushButton,
    QWidget,
)

from .. import widgets as widgets_mod
from ..logic import AUTO_ARCH_LABEL, NO_BIND_LABEL, arch_labels, arch_value
from ..widgets import BaseDialog, Card, DataTable, field_label, mono_text_edit
from ... import baseline as baseline_mod
from ... import presets as presets_mod
from ... import profile as profile_mod
from ...arch import parse_arch_list
from ...config import State
from ...util import KylinPkgError


class PresetDialog(BaseDialog):
    def __init__(self, parent: Optional[QWidget], state: State):
        super().__init__(parent, "从内置预设创建 apt 源配置", min_width=980)
        self.state = state
        self.result_meta: Optional[Dict[str, object]] = None
        self.selected_preset_id: Optional[str] = None
        self.resize(1040, 760)

        self.main_layout.addWidget(
            widgets_mod.hint_label(
                "预设来源：%s（%d 条）。创建后可在“查看/编辑源配置”里修改。"
                % (presets_mod.SOURCE_DOC, len(presets_mod.PRESETS))
            )
        )

        self.table = DataTable(
            [
                ("分组", 165, False),
                ("ID", 180, False),
                ("名称", 320, True),
                ("预设架构", 165, False),
                ("优先级", 70, False),
            ]
        )
        self.table.setMinimumHeight(180)
        rows = []
        for preset in presets_mod.PRESETS:
            rows.append(
                (
                    preset.id,
                    (
                        preset.group,
                        preset.id,
                        preset.name,
                        ",".join(preset.architectures) or "自动",
                        "有" if preset.preferences else "-",
                    ),
                )
            )
        self.table.set_rows(rows)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.main_layout.addWidget(self.table, 3)

        preview_card = Card("源预览")
        self.preview = mono_text_edit(read_only=True)
        self.preview.setMinimumHeight(120)
        preview_card.add_widget(self.preview, 1)
        self.main_layout.addWidget(preview_card, 2)

        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setMinimumWidth(220)
        self.arch_combo = QComboBox()
        self.arch_combo.addItems(arch_labels(include_auto=True))
        self.arch_combo.setCurrentText(AUTO_ARCH_LABEL)
        self.arch_combo.setMinimumWidth(200)
        self.baseline_combo = QComboBox()
        self.baseline_combo.addItem(NO_BIND_LABEL)
        for item in baseline_mod.list_baselines(state):
            self.baseline_combo.addItem(str(item.get("name")))
        self.baseline_combo.setMinimumWidth(200)
        self.force_check = QCheckBox("覆盖同名 profile")

        form.addWidget(field_label("profile 名称："), 0, 0)
        form.addWidget(self.name_edit, 0, 1)
        form.addWidget(field_label("目标架构："), 0, 2)
        form.addWidget(self.arch_combo, 0, 3)
        form.addWidget(field_label("绑定 baseline："), 1, 0)
        form.addWidget(self.baseline_combo, 1, 1)
        form.addWidget(self.force_check, 1, 3)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        self.main_layout.addLayout(form)

        cancel_btn = QPushButton("取消")
        self.create_button = widgets_mod.primary_button("创建")
        cancel_btn.clicked.connect(self.reject)
        self.create_button.clicked.connect(self.do_create)
        self.add_button_bar(right=(cancel_btn, self.create_button))

        if self.table.rows():
            self.table.select_id(self.table.rows()[0], scroll=False)
            self._load_preview()

    def _on_select(self) -> None:
        if self.table.suppress:
            return
        self._load_preview()

    def _load_preview(self) -> None:
        preset_id = self.table.selected_id()
        if not preset_id:
            return
        preset = presets_mod.get_preset(preset_id)
        header = (
            "ID：%s\n名称：%s\n分组：%s\n说明：%s\n预设架构：%s\n优先级配置：%s\n\n"
            % (
                preset.id,
                preset.name,
                preset.group,
                preset.description,
                ", ".join(preset.architectures) or "自动/按机器",
                "有（preferences.d/kylin.pref）" if preset.preferences else "无",
            )
        )
        self.preview.setPlainText(header + presets_mod.preset_text(preset))
        self.name_edit.setText(preset.id)
        self.arch_combo.setCurrentText(AUTO_ARCH_LABEL)

    def do_create(self) -> None:
        preset_id = self.table.selected_id()
        if not preset_id:
            widgets_mod.show_info(self, "提示", "请先选择一个预设")
            return
        name = self.name_edit.text().strip() or preset_id
        arch_text = arch_value(self.arch_combo.currentText())
        bind_text = self.baseline_combo.currentText()
        baseline = None if bind_text == NO_BIND_LABEL else bind_text
        try:
            meta = profile_mod.create_from_preset(
                self.state,
                name,
                preset_id,
                architectures=parse_arch_list(arch_text) if arch_text else (),
                baseline=baseline,
                force=bool(self.force_check.isChecked()),
            )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "创建失败", str(exc))
            return
        self.selected_preset_id = preset_id
        self.result_meta = meta
        self.accept()
