# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""dpkg 基线查看器：搜索包、查看完整 status 段落、复制/导出筛选结果。"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QWidget,
)
from PyQt5.QtCore import Qt

from .. import widgets as widgets_mod
from ..widgets import BaseDialog, Card, DataTable, field_label, mono_text_edit
from ... import baseline as baseline_mod
from ...config import State
from ...util import KylinPkgError

MAX_ROWS = 500


class BaselineViewerDialog(BaseDialog):
    def __init__(
        self,
        parent: Optional[QWidget],
        state: State,
        app,
        name: str = "",
    ):
        super().__init__(parent, "查看 dpkg 基线", min_width=900)
        self.state = state
        self.app = app
        self.target = name
        self.resize(1080, 700)

        state_names = {
            str(meta.get("name")) for meta in baseline_mod.list_baselines(state)
        }
        self.name_by_label: Dict[str, Tuple[str, bool]] = {}
        self.labels: List[str] = []
        for item in baseline_mod.list_baselines(state):
            label = str(item.get("name"))
            self.name_by_label[label] = (label, False)
            self.labels.append(label)
        for item in baseline_mod.list_builtin_baselines():
            label = str(item.get("name"))
            if label in state_names:
                continue
            shown = label + "（内置）"
            self.name_by_label[shown] = (label, True)
            self.labels.append(shown)
        initial_label = name if name in self.name_by_label else name + "（内置）"
        if initial_label not in self.name_by_label:
            initial_label = self.labels[0] if self.labels else name

        self.current_name = name
        self.records: List[Dict[str, object]] = []
        self.filtered: List[Dict[str, object]] = []
        self.visible: Dict[str, Dict[str, object]] = {}

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(field_label("基线："))
        self.combo = QComboBox()
        self.combo.addItems(self.labels)
        self.combo.setCurrentText(initial_label)
        self.combo.setMinimumWidth(240)
        top.addWidget(self.combo)
        self.info_label = QLabel("")
        self.info_label.setObjectName("HintLabel")
        self.info_label.setWordWrap(True)
        top.addWidget(self.info_label, 1)
        self.main_layout.addLayout(top)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        search_row.addWidget(field_label("搜索包："))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("包名 / 版本 / 架构 / 状态")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(240)
        search_row.addWidget(self.search_edit)
        self.installed_check = QCheckBox("仅已安装")
        self.all_fields_check = QCheckBox("搜索全部字段")
        search_row.addWidget(self.installed_check)
        search_row.addWidget(self.all_fields_check)
        search_row.addWidget(
            widgets_mod.hint_label("包名/版本/架构/状态，勾选后可搜 Depends、Description")
        )
        search_row.addStretch(1)
        self.main_layout.addLayout(search_row)

        splitter = QSplitter(Qt.Horizontal)
        self.table = DataTable(
            [
                ("软件包", 170, True),
                ("版本", 150, False),
                ("架构", 70, False),
                ("状态", 110, False),
            ]
        )
        self.table.setMinimumWidth(420)
        splitter.addWidget(self.table)

        right_card = Card("包信息（原始 status 段落）")
        self.detail = mono_text_edit(read_only=True)
        self.detail.setMinimumWidth(320)
        right_card.add_widget(self.detail, 1)
        splitter.addWidget(right_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([620, 420])
        self.main_layout.addWidget(splitter, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.count_label = QLabel("")
        self.count_label.setObjectName("HintLabel")
        bottom.addWidget(self.count_label)
        bottom.addStretch(1)
        copy_btn = QPushButton("复制包信息")
        export_btn = QPushButton("导出筛选结果")
        close_btn = QPushButton("关闭")
        copy_btn.clicked.connect(self.copy_record)
        export_btn.clicked.connect(self.export_filtered)
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(copy_btn)
        bottom.addWidget(export_btn)
        bottom.addWidget(close_btn)
        self.main_layout.addLayout(bottom)

        self.combo.currentIndexChanged.connect(lambda _index: self.load_baseline())
        self.search_edit.textChanged.connect(lambda _text: self.apply_filter())
        self.installed_check.stateChanged.connect(lambda _state: self.apply_filter())
        self.all_fields_check.stateChanged.connect(lambda _state: self.apply_filter())
        self.table.itemSelectionChanged.connect(self.show_detail)

        self.load_baseline()

    # ------------------------------------------------------------ 数据加载
    def load_baseline(self) -> None:
        label = self.combo.currentText()
        real, force_builtin = self.name_by_label.get(label, (label, False))
        try:
            data = baseline_mod.open_baseline(
                self.state, str(real), use_builtin=bool(force_builtin)
            )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "无法打开", str(exc))
            return
        meta = data["meta"] or {}
        self.current_name = str(real)
        self.records = list(data["records"] or [])
        self.setWindowTitle("查看 dpkg 基线 - %s" % real)
        source = "内置基线（只读）" if data["source"] == "builtin" else "本机状态目录"
        self.info_label.setText(
            "来源：%s   记录 %s 条   已安装 %s   架构 %s   内核 %s"
            % (
                source,
                len(self.records),
                meta.get("installed_count", "-"),
                ",".join(str(a) for a in meta.get("architectures") or []) or "-",
                meta.get("kernel_version", "-"),
            )
        )
        self.apply_filter()

    def apply_filter(self) -> None:
        filtered = baseline_mod.filter_records(
            list(self.records),
            keyword=self.search_edit.text(),
            installed_only=bool(self.installed_check.isChecked()),
            all_fields=bool(self.all_fields_check.isChecked()),
        )
        self.filtered = filtered
        self.visible = {}
        rows = []
        for index, record in enumerate(filtered[:MAX_ROWS]):
            rid = str(index)
            self.visible[rid] = record
            rows.append(
                (
                    rid,
                    (
                        record["package"],
                        record["version"] or "-",
                        record["architecture"],
                        "已安装" if record["installed"] else (record["status"] or "-"),
                    ),
                )
            )
        self.table.set_rows(rows)
        extra = (
            "；仅显示前 %d 条，请细化搜索关键字" % MAX_ROWS
            if len(filtered) > MAX_ROWS
            else ""
        )
        self.count_label.setText(
            "共 %d 条记录，匹配 %d 条%s" % (len(self.records), len(filtered), extra)
        )
        if rows:
            self.table.select_id("0", scroll=False)
        self.show_detail()

    # ------------------------------------------------------------ 交互
    def selected_record(self) -> Optional[Dict[str, object]]:
        rid = self.table.selected_id()
        return self.visible.get(rid) if rid else None

    def show_detail(self) -> None:
        if not hasattr(self, "detail"):
            return
        record = self.selected_record()
        if record:
            text = "软件包：%s   版本：%s   架构：%s   状态：%s\n%s\n\n%s" % (
                record["package"],
                record["version"] or "-",
                record["architecture"],
                record["status"] or "-",
                "-" * 60,
                record["raw"],
            )
        else:
            text = "选择左侧包记录查看完整 status 段落"
        self.detail.setPlainText(text)

    def copy_record(self) -> None:
        record = self.selected_record()
        if not record:
            widgets_mod.show_info(self, "提示", "请先选择一条包记录")
            return
        widgets_mod.copy_text(str(record["raw"]))
        if self.app is not None:
            self.app._set_status("已复制 %s 的 status 段落" % record["package"])

    def export_filtered(self) -> None:
        filtered = list(self.filtered or [])
        if not filtered:
            widgets_mod.show_info(self, "提示", "当前筛选结果为空")
            return
        path = widgets_mod.save_file(
            self,
            "导出筛选结果",
            initialfile="kylinpkg-%s-query.txt" % self.current_name,
            defaultextension=".txt",
            filter_str="文本文件 (*.txt);;所有文件 (*)",
        )
        if not path:
            return
        try:
            Path(path).write_text(
                "\n\n".join(str(record["raw"]) for record in filtered) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            widgets_mod.show_error(self, "导出失败", str(exc))
            return
        if self.app is not None:
            self.app._append_log("已导出 %d 条包记录：%s" % (len(filtered), path))
            self.app._set_status("已导出 %d 条包记录" % len(filtered))
