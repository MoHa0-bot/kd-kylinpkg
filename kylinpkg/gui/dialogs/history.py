# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""下载任务记录对话框。"""

from __future__ import annotations

from typing import Dict, Optional

from PyQt5.QtWidgets import QPushButton, QWidget

from .. import widgets as widgets_mod
from ..widgets import BaseDialog, DataTable
from ... import history as history_mod
from ...config import State
from ...util import KylinPkgError, human_size


class HistoryDialog(BaseDialog):
    def __init__(self, parent: Optional[QWidget], app, state: State):
        super().__init__(parent, "下载任务记录", min_width=900)
        self.app = app
        self.state = state
        self.entries: Dict[str, Dict[str, object]] = {}
        self.resize(1060, 560)

        self.table = DataTable(
            [
                ("时间", 150, False),
                ("状态", 60, False),
                ("profile", 120, False),
                ("架构", 100, False),
                ("基线", 110, False),
                ("软件包", 220, True),
                ("输出目录", 220, True),
            ]
        )
        self.table.cellDoubleClicked.connect(lambda _row, _col: self.apply_to_current())
        self.main_layout.addWidget(self.table, 1)

        redo_btn = QPushButton("重新下载")
        apply_btn = QPushButton("应用到当前参数")
        remove_btn = widgets_mod.danger_button("删除记录")
        refresh_btn = QPushButton("刷新")
        close_btn = QPushButton("关闭")
        redo_btn.clicked.connect(self.redo)
        apply_btn.clicked.connect(self.apply_to_current)
        remove_btn.clicked.connect(self.remove_record)
        refresh_btn.clicked.connect(self.refresh)
        close_btn.clicked.connect(self.accept)
        self.add_button_bar(
            left=(redo_btn, apply_btn, remove_btn, refresh_btn),
            right=(close_btn,),
        )

        self.refresh()

    def refresh(self) -> None:
        selected = self.table.selected_id()
        rows = []
        self.entries = {}
        for entry in history_mod.list_tasks(self.state):
            task_id = str(entry.get("id") or "")
            self.entries[task_id] = entry
            baseline = entry.get("baseline")
            rows.append(
                (
                    task_id,
                    (
                        str(entry.get("created_at", "")).replace("T", " "),
                        history_mod.status_label(str(entry.get("status", ""))),
                        entry.get("profile", ""),
                        ",".join(str(a) for a in entry.get("architectures") or []),
                        baseline if baseline else "全量",
                        " ".join(str(s) for s in entry.get("requested") or []),
                        entry.get("output", ""),
                    ),
                )
            )
        self.table.set_rows(rows)
        if selected and selected in self.entries:
            self.table.select_id(selected)

    def selected_entry(self) -> Optional[Dict[str, object]]:
        task_id = self.table.selected_id()
        if not task_id:
            widgets_mod.show_info(self, "任务记录", "请先选择一条任务记录")
            return None
        return self.entries.get(task_id)

    def redo(self) -> None:
        entry = self.selected_entry()
        if entry is None:
            return
        if self.app.busy:
            widgets_mod.show_info(
                self, "任务记录", "当前有任务正在执行，请等它结束后再试"
            )
            return

        def work() -> str:
            result = history_mod.redo_task(self.state, entry, log=self.app._log)
            if result.get("reused"):
                return "重新下载：结果已存在且校验通过，未重复下载"
            return "重新下载完成：%s 个包，%s" % (
                result.get("total", 0),
                human_size(int(result.get("total_bytes", 0))),
            )

        def done(text: object) -> None:
            self.refresh()
            self.app._set_status(str(text))

        self.app._start_task(work, "重新下载", on_success=done)

    def apply_to_current(self) -> None:
        entry = self.selected_entry()
        if entry is None:
            return
        try:
            self.app._apply_history_params(entry)
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "套用失败", str(exc))
            return
        self.accept()

    def remove_record(self) -> None:
        entry = self.selected_entry()
        if entry is None:
            return
        if not widgets_mod.ask_yes_no(
            self,
            "删除记录",
            "删除任务 %s 的记录？\n已下载的文件不受影响。" % entry.get("id"),
        ):
            return
        try:
            history_mod.remove_task(self.state, str(entry.get("id")))
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "删除失败", str(exc))
            return
        self.refresh()
