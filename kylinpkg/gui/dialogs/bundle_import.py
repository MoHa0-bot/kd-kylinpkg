# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""导入其他主机配置（收集包 / sosreport）对话框。"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QWidget,
)

from .. import widgets as widgets_mod
from ..logic import AUTO_ARCH_LABEL, arch_labels, arch_value, user_pick_dir
from ..widgets import BaseDialog, Card, field_label
from ... import bundle as bundle_mod
from ...arch import parse_arch_list
from ...config import State
from ...util import KylinPkgError

_BUNDLE_FILTER = "kylinpkg 收集包 (*.tar.gz *.tgz);;所有文件 (*)"


class BundleImportDialog(BaseDialog):
    def __init__(self, parent: Optional[QWidget], state: State, app):
        super().__init__(parent, "导入其他主机配置", min_width=680)
        self.state = state
        self.app = app
        self.result: Optional[Dict[str, object]] = None

        intro = QHBoxLayout()
        intro.setSpacing(8)
        intro.addWidget(
            widgets_mod.hint_label(
                "支持 kylinpkg 收集包（.tar.gz）和 sosreport 解包目录。"
            )
        )
        intro.addStretch(1)
        manual_btn = QPushButton("使用手册")
        script_btn = QPushButton("下载收集脚本")
        manual_btn.clicked.connect(
            lambda: self.app._save_collector_asset(
                "README.md", "kylinpkg-collect-使用手册.md", self
            )
        )
        script_btn.clicked.connect(
            lambda: self.app._save_collector_asset(
                "kylinpkg-collect.sh", "kylinpkg-collect.sh", self
            )
        )
        intro.addWidget(script_btn)
        intro.addWidget(manual_btn)
        self.main_layout.addLayout(intro)

        # 第 1 步：选择收集包 / sosreport 目录
        step1 = Card("1 · 选择收集包或 sosreport 目录")
        grid1 = QGridLayout()
        grid1.setHorizontalSpacing(6)
        grid1.setVerticalSpacing(6)
        grid1.setColumnStretch(1, 1)
        self.archive_edit = QLineEdit()
        choose_file_btn = QPushButton("选择文件")
        choose_dir_btn = QPushButton("选择目录")
        choose_file_btn.clicked.connect(self._choose_file)
        choose_dir_btn.clicked.connect(self._choose_dir)
        grid1.addWidget(field_label("收集包/目录："), 0, 0)
        grid1.addWidget(self.archive_edit, 0, 1)
        grid1.addWidget(choose_file_btn, 0, 2)
        grid1.addWidget(choose_dir_btn, 0, 3)
        grid1.addWidget(
            widgets_mod.hint_label(
                "sosreport 不含完整 dpkg status，baseline 将由 dpkg -l 重建（不含依赖字段）"
            ),
            1,
            1,
            1,
            3,
        )
        step1.add_layout(grid1)
        self.main_layout.addWidget(step1)

        # 第 2 步：导入设置
        step2 = Card("2 · 导入设置")
        grid2 = QGridLayout()
        grid2.setHorizontalSpacing(6)
        grid2.setVerticalSpacing(6)
        grid2.setColumnStretch(1, 1)
        self.profile_edit = QLineEdit()
        self.baseline_edit = QLineEdit()
        self.arch_combo = QComboBox()
        self.arch_combo.addItems(arch_labels(include_auto=True))
        self.arch_combo.setCurrentText(AUTO_ARCH_LABEL)
        self.bind_check = QCheckBox("绑定为 profile 默认基线")
        self.bind_check.setChecked(True)
        self.force_check = QCheckBox("覆盖同名 profile/baseline")

        grid2.addWidget(field_label("profile 名称："), 0, 0)
        grid2.addWidget(self.profile_edit, 0, 1)
        grid2.addWidget(widgets_mod.hint_label("留空则用收集包中的主机名"), 1, 1)
        grid2.addWidget(field_label("baseline 名称："), 2, 0)
        grid2.addWidget(self.baseline_edit, 2, 1)
        grid2.addWidget(widgets_mod.hint_label("留空则用 <profile>-baseline"), 3, 1)
        grid2.addWidget(field_label("目标架构："), 4, 0)
        grid2.addWidget(self.arch_combo, 4, 1)
        grid2.addWidget(
            widgets_mod.hint_label("自动：使用包内 dpkg status 的架构"), 5, 1
        )
        options = QHBoxLayout()
        options.setSpacing(14)
        options.addWidget(self.bind_check)
        options.addWidget(self.force_check)
        options.addStretch(1)
        grid2.addLayout(options, 6, 0, 1, 2)
        step2.add_layout(grid2)
        self.main_layout.addWidget(step2)

        cancel_btn = QPushButton("取消")
        self.import_button = widgets_mod.primary_button("导入")
        cancel_btn.clicked.connect(self.reject)
        self.import_button.clicked.connect(self.do_import)
        self.add_button_bar(right=(cancel_btn, self.import_button))

    def _choose_file(self) -> None:
        chosen = widgets_mod.pick_file(
            self,
            "选择收集包",
            _BUNDLE_FILTER,
            initialdir=user_pick_dir(),
        )
        if chosen:
            self.archive_edit.setText(chosen)

    def _choose_dir(self) -> None:
        chosen = widgets_mod.pick_dir(
            self, "选择 sosreport 解包目录", initialdir=user_pick_dir()
        )
        if chosen:
            self.archive_edit.setText(chosen)

    def do_import(self) -> None:
        archive = self.archive_edit.text().strip()
        if not archive:
            widgets_mod.show_error(self, "导入失败", "请选择收集包文件或 sosreport 目录")
            return
        self.app._set_status("正在导入其他主机配置")
        app_qt = QApplication.instance()
        if app_qt is not None:
            app_qt.processEvents()
        try:
            arch_text = arch_value(self.arch_combo.currentText())
            result = bundle_mod.import_bundle(
                self.state,
                Path(archive),
                profile_name=self.profile_edit.text().strip() or None,
                baseline_name=self.baseline_edit.text().strip() or None,
                architectures=parse_arch_list(arch_text) if arch_text.strip() else None,
                bind_baseline=bool(self.bind_check.isChecked()),
                force=bool(self.force_check.isChecked()),
            )
        except KylinPkgError as exc:
            self.app._set_status("导入失败")
            widgets_mod.show_error(self, "导入失败", str(exc))
            return
        self.result = result
        self.accept()
