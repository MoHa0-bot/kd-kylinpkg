# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""软件包版本选择对话框。"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from PyQt5.QtWidgets import QLabel, QPushButton, QWidget

from .. import widgets as widgets_mod
from ..theme import ui_font
from ..widgets import BaseDialog, DataTable


class VersionPickerDialog(BaseDialog):
    def __init__(
        self,
        parent: Optional[QWidget],
        package: str,
        data: Dict[str, object],
        on_add: Optional[Callable[[str, List[str]], None]] = None,
    ):
        super().__init__(parent, "选择版本 - %s" % package, min_width=860)
        self.package = package
        self.data = data
        self.versions = list(data.get("versions") or [])
        self.on_add = on_add
        self.resize(1040, 560)

        header = QLabel(
            "软件包：%s    已安装：%s    候选：%s"
            % (
                package,
                data.get("installed") or "无",
                data.get("candidate") or "无",
            )
        )
        header.setFont(ui_font(10, bold=True))
        self.main_layout.addWidget(header)
        self.main_layout.addWidget(
            widgets_mod.hint_label(
                "按住 Ctrl/Shift 可多选。同一软件包的多个版本会分别解析，"
                "最终合并到同一个输出目录和离线源。"
            )
        )

        self.table = DataTable(
            [
                ("版本", 190, False),
                ("优先级", 70, False),
                ("状态", 110, False),
                ("架构", 110, False),
                ("可下载", 70, False),
                ("来源", 360, True),
            ],
            multi_select=True,
        )
        rows = []
        for index, item in enumerate(self.versions):
            status = []
            if item.get("installed"):
                status.append("已安装")
            if item.get("candidate"):
                status.append("候选")
            rows.append(
                (
                    str(index),
                    (
                        item.get("version", ""),
                        item.get("priority", ""),
                        "/".join(status) or "-",
                        ",".join(item.get("architectures") or []) or "-",
                        "是" if item.get("downloadable") else "否",
                        "; ".join(item.get("sources") or []) or "-",
                    ),
                )
            )
        self.table.set_rows(rows)
        self.main_layout.addWidget(self.table, 1)

        cancel_btn = QPushButton("取消")
        self.add_button = widgets_mod.primary_button("加入软件包列表")
        cancel_btn.clicked.connect(self.reject)
        self.add_button.clicked.connect(self.add_selected)
        self.add_button_bar(right=(cancel_btn, self.add_button))

    def add_selected(self) -> None:
        selection = self.table.selected_ids()
        if not selection:
            widgets_mod.show_info(self, "提示", "请先选择版本")
            return
        chosen: List[str] = []
        skipped: List[str] = []
        for iid in selection:
            item = self.versions[int(iid)]
            if not item.get("downloadable"):
                skipped.append(str(item.get("version")))
                continue
            spec = "%s=%s" % (self.package, item.get("version"))
            if spec not in chosen:
                chosen.append(spec)
        if skipped:
            widgets_mod.show_warning(
                self,
                "部分版本不可下载",
                "以下版本没有可下载的源，已跳过：\n%s" % "\n".join(skipped),
            )
        if not chosen:
            return
        if self.on_add is not None:
            self.on_add(" ".join(chosen), chosen)
        self.accept()
