# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""隔离索引包名搜索结果选择。"""

from typing import Dict, Optional

from PyQt5.QtWidgets import QLabel, QPushButton, QWidget

from .. import widgets as widgets_mod
from ..widgets import BaseDialog, DataTable


class PackageSearchDialog(BaseDialog):
    def __init__(self, parent: Optional[QWidget], data: Dict[str, object]):
        super().__init__(parent, "搜索软件包", min_width=480)
        self.packages = list(data.get("packages") or [])
        self.main_layout.addWidget(QLabel(
            "关键字：%s    匹配 %d 个，显示 %d 个。按 Ctrl/Shift 多选。"
            % (data.get("keyword"), data.get("total", 0), len(self.packages))
        ))
        self.table = DataTable([("包名", 400, True)], multi_select=True)
        self.table.set_rows([(str(i), (name,)) for i, name in enumerate(self.packages)])
        self.main_layout.addWidget(self.table, 1)
        cancel = QPushButton("取消")
        add = widgets_mod.primary_button("加入软件包列表")
        cancel.clicked.connect(self.reject)
        add.clicked.connect(self.accept)
        self.add_button_bar(right=(cancel, add))
        self.resize(560, 440)

    def selected_packages(self):
        return [self.packages[int(i)] for i in self.table.selected_ids()]
