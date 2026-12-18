# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""查看/编辑 apt 源配置对话框（含配置名称/目标架构、文件编辑与复制粘贴）。"""

from __future__ import annotations

from typing import Dict, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence, QTextCursor
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QShortcut,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .. import logic as logic_mod
from .. import widgets as widgets_mod
from ..widgets import BaseDialog, Card, DataTable, field_label, mono_text_edit
from .arch_picker import pick_archs
from ... import deb822
from ... import profile as profile_mod
from ...arch import parse_arch_list
from ...config import State
from ...util import KylinPkgError, human_size


class ProfileEditorDialog(BaseDialog):
    def __init__(
        self,
        parent: Optional[QWidget],
        state: State,
        profile_name: str,
        app,
    ):
        super().__init__(
            parent, "查看/编辑 apt 源配置 - %s" % profile_name, min_width=980
        )
        self.state = state
        self.app = app
        self.profile_name = profile_name
        self.current_rel: Optional[str] = None
        self.dirty = False
        self.loading = False
        self.items_by_rel: Dict[str, Dict[str, object]] = {}
        self.resize(1120, 800)

        self._build_ui()
        self._connect_signals()
        self.refresh_files()

    # -------------------------------------------------------------- 构建 UI
    def _build_ui(self) -> None:
        meta = profile_mod.load_profile(self.state, self.profile_name)

        info_card = Card("配置信息")
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(field_label("配置名称："))
        self.name_edit = QLineEdit(self.profile_name)
        self.name_edit.setMinimumWidth(200)
        row.addWidget(self.name_edit)
        row.addWidget(field_label("目标架构："))
        self.arch_edit = QLineEdit(
            ",".join(str(a) for a in meta.get("architectures") or [])
        )
        self.arch_edit.setMinimumWidth(180)
        row.addWidget(self.arch_edit)
        self.arch_pick_btn = QPushButton("选择")
        row.addWidget(self.arch_pick_btn)
        row.addStretch(1)
        self.apply_btn = QPushButton("应用")
        self.clear_cache_btn = QPushButton("清空隔离缓存")
        row.addWidget(self.apply_btn)
        row.addWidget(self.clear_cache_btn)
        info_card.add_layout(row)
        info_card.add_widget(
            widgets_mod.hint_label(
                "架构可用逗号分隔多个（如 amd64,i386）；改名会同时迁移隔离索引与任务记录。"
                "左侧路径、默认基线、源条数在下方信息行显示。",
                wrap=True,
            )
        )
        self.info_label = QLabel(
            logic_mod.profile_info_line(self.state, self.profile_name)
        )
        self.info_label.setObjectName("HintLabel")
        self.info_label.setWordWrap(True)
        info_card.add_widget(self.info_label)
        self.main_layout.addWidget(info_card)

        self.main_layout.addWidget(
            widgets_mod.hint_label(
                "下面按文件编辑源内容；保存后索引指纹会变化，下次解析自动刷新索引；keyring 文件只读。"
            )
        )

        splitter = QSplitter(Qt.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.table = DataTable(
            [
                ("文件", 220, True),
                ("类型", 140, False),
                ("大小", 70, False),
                ("可编辑", 60, False),
            ]
        )
        self.table.setMinimumWidth(360)
        left_layout.addWidget(self.table)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(6)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        toolbar.addWidget(widgets_mod.hint_label("当前文件："))
        self.current_label = QLabel("未选择")
        toolbar.addWidget(self.current_label)
        toolbar.addStretch(1)
        self.copy_all_btn = QPushButton("复制全部")
        self.paste_btn = QPushButton("粘贴")
        self.select_all_btn = QPushButton("全选")
        toolbar.addWidget(self.copy_all_btn)
        toolbar.addWidget(self.paste_btn)
        toolbar.addWidget(self.select_all_btn)
        right_layout.addLayout(toolbar)
        self.editor = mono_text_edit(read_only=True)
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        right_layout.addWidget(self.editor, 1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([420, 620])
        self.main_layout.addWidget(splitter, 1)

        self.status_label = QLabel("选择左侧文件进行查看/编辑")
        self.status_label.setObjectName("HintLabel")
        self.status_label.setWordWrap(True)
        self.main_layout.addWidget(self.status_label)

        self.new_btn = QPushButton("新建源文件")
        self.validate_btn = QPushButton("验证")
        self.close_btn = QPushButton("关闭")
        self.delete_btn = widgets_mod.danger_button("删除")
        self.revert_btn = QPushButton("还原")
        self.save_btn = widgets_mod.primary_button("保存")
        self.add_button_bar(
            left=(self.new_btn, self.validate_btn),
            right=(
                self.close_btn,
                self.delete_btn,
                self.revert_btn,
                self.save_btn,
            ),
        )

        self.save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        self.save_shortcut.activated.connect(self.do_save)

    def _connect_signals(self) -> None:
        self.table.itemSelectionChanged.connect(self._on_select)
        self.editor.textChanged.connect(self._on_text_changed)
        self.name_edit.returnPressed.connect(self.do_apply_info)
        self.arch_edit.returnPressed.connect(self.do_apply_info)
        self.apply_btn.clicked.connect(self.do_apply_info)
        self.clear_cache_btn.clicked.connect(self.do_clear_cache)
        self.arch_pick_btn.clicked.connect(self._pick_archs)
        self.copy_all_btn.clicked.connect(self.do_copy_all)
        self.paste_btn.clicked.connect(self.do_paste)
        self.select_all_btn.clicked.connect(self.do_select_all)
        self.new_btn.clicked.connect(self.do_new)
        self.validate_btn.clicked.connect(self.do_validate)
        self.close_btn.clicked.connect(self.close_editor)
        self.delete_btn.clicked.connect(self.do_delete)
        self.revert_btn.clicked.connect(self.do_revert)
        self.save_btn.clicked.connect(self.do_save)

    # -------------------------------------------------------------- 辅助
    def _set_status_text(self, text: str) -> None:
        self.status_label.setText(text)

    def _find_item(self, rel: Optional[str]) -> Optional[Dict[str, object]]:
        if not rel:
            return None
        return self.items_by_rel.get(str(rel))

    def _update_title(self) -> None:
        mark = " *" if self.dirty else ""
        self.setWindowTitle(
            "查看/编辑 apt 源配置 - %s%s" % (self.profile_name, mark)
        )

    def _set_dirty(self, dirty: bool) -> None:
        self.dirty = bool(dirty)
        self._update_title()

    def _update_buttons(self) -> None:
        item = self._find_item(self.current_rel)
        editable = bool(item and item.get("editable"))
        for button in (
            self.save_btn,
            self.revert_btn,
            self.delete_btn,
            self.paste_btn,
        ):
            button.setEnabled(editable)
        # 只读 keyring 仍保持可选中/复制能力，仅屏蔽输入
        self.editor.setReadOnly(not editable)
        self.save_shortcut.setEnabled(editable)

    def _pick_archs(self) -> None:
        picked = pick_archs(self, self.arch_edit.text())
        if picked:
            self.arch_edit.setText(picked)

    # -------------------------------------------------------------- 文件操作
    def refresh_files(self, select: Optional[str] = None) -> None:
        items = profile_mod.profile_files(self.state, self.profile_name)
        self.items_by_rel = {str(item["path"]): item for item in items}
        rows = []
        for item in items:
            rows.append(
                (
                    str(item["path"]),
                    (
                        item.get("path"),
                        item.get("role"),
                        human_size(int(item.get("size", 0))),
                        "是" if item.get("editable") else "否",
                    ),
                )
            )
        self.table.set_rows(rows)
        target = select or self.current_rel
        if target not in self.items_by_rel:
            if "sources.list" in self.items_by_rel:
                target = "sources.list"
            elif items:
                target = str(items[0]["path"])
            else:
                target = None
        if target:
            self.table.suppress = True
            try:
                self.table.select_id(str(target), scroll=True)
            finally:
                self.table.suppress = False
            self.load_file(str(target), force=True)
        else:
            self.loading = True
            self.editor.clear()
            self.loading = False
            self.current_rel = None
            self.current_label.setText("未选择")
            self._set_dirty(False)
            self._update_buttons()

    def load_file(self, rel: str, force: bool = False) -> None:
        if self.dirty and not force:
            if not widgets_mod.ask_yes_no(
                self, "未保存", "当前文件有未保存修改，切换将丢失，继续？"
            ):
                if self.current_rel:
                    self.table.suppress = True
                    try:
                        self.table.select_id(str(self.current_rel), scroll=False)
                    finally:
                        self.table.suppress = False
                return
        item = self._find_item(rel)
        if item is None:
            return
        self.loading = True
        self.editor.clear()
        if item.get("editable"):
            try:
                content = profile_mod.read_profile_file(
                    self.state, self.profile_name, rel
                )
            except KylinPkgError as exc:
                self.editor.setPlainText("读取失败：%s\n" % exc)
                self.loading = False
                self.current_rel = rel
                self._set_dirty(False)
                self._update_buttons()
                self.current_label.setText(str(rel))
                return
            self.editor.setPlainText(content)
        else:
            self.editor.setPlainText(
                "该文件是二进制 keyring 或不允许编辑。\n"
                "keyring 由导入源配置/收集包自动管理，不在此处编辑。\n"
                "（内容可按 Ctrl+A / Ctrl+C 复制，或点右上角“复制全部”）\n"
            )
        self.editor.document().setModified(False)
        self.loading = False
        self.current_rel = rel
        self._set_dirty(False)
        self.current_label.setText(str(rel))
        self._update_buttons()
        cursor = self.editor.textCursor()
        cursor.movePosition(QTextCursor.Start)
        self.editor.setTextCursor(cursor)
        self._set_status_text(
            "当前文件：%s（%d 行；Ctrl+A 全选、Ctrl+C 复制）"
            % (rel, self.editor.document().blockCount())
        )

    def _on_select(self) -> None:
        if self.table.suppress:
            return
        rel = self.table.selected_id()
        if rel:
            self.load_file(rel)

    def _on_text_changed(self) -> None:
        if self.loading:
            return
        item = self._find_item(self.current_rel)
        if not (item and item.get("editable")):
            return
        if not self.dirty:
            self._set_dirty(True)
        self._set_status_text("未保存修改：%s" % (self.current_rel or ""))

    # -------------------------------------------------------------- 按钮动作
    def do_save(self) -> None:
        rel = self.current_rel
        item = self._find_item(rel)
        if not rel or not item or not item.get("editable"):
            return
        content = self.editor.toPlainText()
        try:
            meta = profile_mod.write_profile_file(
                self.state, self.profile_name, str(rel), content
            )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "保存失败", str(exc))
            return
        self.refresh_files(select=str(rel))
        self.app.refresh_profiles(select=self.profile_name)
        warnings = meta.get("warnings") or []
        self._set_status_text(
            "已保存：%s%s" % (rel, ("；" + "；".join(warnings)) if warnings else "")
        )
        self.app._append_log("已保存 profile %s / %s" % (self.profile_name, rel))

    def do_revert(self) -> None:
        if self.current_rel:
            self.load_file(str(self.current_rel), force=True)
            self._set_status_text("已还原：%s" % self.current_rel)

    def do_copy_all(self) -> None:
        content = self.editor.toPlainText()
        if not content:
            self._set_status_text("当前文件没有内容可复制")
            return
        widgets_mod.copy_text(content)
        lines = self.editor.document().blockCount()
        self._set_status_text(
            "已复制 %d 行到剪贴板（%s）" % (lines, self.current_rel or "-")
        )

    def do_paste(self) -> None:
        item = self._find_item(self.current_rel)
        if not item or not item.get("editable"):
            return
        content = widgets_mod.clipboard_text()
        if not content:
            self._set_status_text("剪贴板为空")
            return
        self.editor.insertPlainText(content)
        self.editor.setFocus()

    def do_select_all(self) -> None:
        self.editor.selectAll()
        self._set_status_text("已全选当前文件（Ctrl+C 复制）")

    def do_new(self) -> None:
        filename, ok = QInputDialog.getText(
            self,
            "新建源文件",
            "文件名（.list 或 .sources；将放到 sources.list.d/）：",
            QLineEdit.Normal,
            "extra.list",
        )
        if not ok or not filename:
            return
        filename = filename.strip()
        if not filename:
            return
        if not filename.endswith((".list", ".sources")):
            filename += ".list"
        rel = "sources.list.d/" + filename
        if rel in self.items_by_rel:
            widgets_mod.show_error(self, "新建失败", "文件已存在：%s" % rel)
            return
        try:
            profile_mod.write_profile_file(
                self.state, self.profile_name, rel, "# new apt source\n"
            )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "新建失败", str(exc))
            return
        self._set_dirty(False)
        self.refresh_files(select=rel)
        self.app.refresh_profiles(select=self.profile_name)
        self.app._append_log("已新建源文件：%s" % rel)

    def do_delete(self) -> None:
        rel = self.current_rel
        item = self._find_item(rel)
        if not rel or not item or not item.get("editable"):
            return
        if not widgets_mod.ask_yes_no(
            self,
            "删除文件",
            "删除/清空 %s？\n该操作会立即修改 profile。" % rel,
        ):
            return
        try:
            meta = profile_mod.delete_profile_file(
                self.state, self.profile_name, str(rel)
            )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "删除失败", str(exc))
            return
        self.current_rel = None
        self._set_dirty(False)
        self.refresh_files()
        self.app.refresh_profiles(select=self.profile_name)
        warnings = meta.get("warnings") or []
        self._set_status_text(
            "已删除/清空：%s%s" % (rel, ("；" + "；".join(warnings)) if warnings else "")
        )
        self.app._append_log(
            "已删除/清空 profile %s / %s" % (self.profile_name, rel)
        )

    def do_validate(self) -> None:
        rel = self.current_rel
        if not rel:
            return
        content = self.editor.toPlainText()
        if str(rel) == "sources.list" or str(rel).startswith("sources.list.d/"):
            try:
                entries = deb822.parse_sources_text(content, str(rel))
            except KylinPkgError as exc:
                self._set_status_text("解析失败：%s" % exc)
                return
            warnings = deb822.validate_sources(entries)
            message = "解析到 %d 条源" % len(entries)
            if warnings:
                message += "；" + "；".join(warnings)
            self._set_status_text(message)
        else:
            self._set_status_text("该文件不是 apt 源文件，保存后由 apt 解释")

    def do_apply_info(self) -> None:
        """应用顶部的配置名称与目标架构改动。"""
        if self.dirty:
            if not widgets_mod.ask_yes_no(
                self,
                "未保存",
                "当前文件有未保存修改，改名/改架构会重新加载文件，继续？",
            ):
                return
            self._set_dirty(False)
        original_name = self.profile_name
        old = self.profile_name
        new = self.name_edit.text().strip()
        arch_text = self.arch_edit.text().strip()
        changed = False
        if new and new != old:
            if not widgets_mod.ask_yes_no(
                self,
                "重命名配置",
                "把配置 %s 改名为 %s？\n\n"
                "· 会同时迁移隔离 apt 索引目录（免去重新下载索引）\n"
                "· 任务记录里的引用会一并更新\n"
                "· 已下载到磁盘的离线源目录不会重命名" % (old, new),
            ):
                return
            try:
                profile_mod.rename_profile(self.state, old, new)
            except KylinPkgError as exc:
                widgets_mod.show_error(self, "改名失败", str(exc))
                return
            self.app._append_log("profile 已重命名：%s → %s" % (old, new))
            self.profile_name = new
            self.refresh_files()
            self.app.refresh_profiles(select=new)
            self.app._sync_profile_combo(new)
            changed = True
            old = new
            self._set_status_text("已重命名：%s → %s" % (original_name, new))

        if arch_text:
            try:
                archs = parse_arch_list(arch_text)
            except KylinPkgError as exc:
                widgets_mod.show_error(self, "架构修改失败", str(exc))
                return
            try:
                current_meta = profile_mod.load_profile(self.state, self.profile_name)
                current_archs = [
                    str(a) for a in current_meta.get("architectures") or []
                ]
            except KylinPkgError:
                current_archs = []
            if [str(a) for a in archs] == current_archs:
                arch_text = ""
        if arch_text:
            try:
                archs = parse_arch_list(arch_text)
                meta = profile_mod.update_architectures(
                    self.state, self.profile_name, archs
                )
            except KylinPkgError as exc:
                message = str(exc)
                if "基线" not in message and "baseline" not in message:
                    widgets_mod.show_error(self, "架构修改失败", message)
                    return
                if not widgets_mod.ask_yes_no(
                    self,
                    "基线不兼容",
                    "%s\n\n是否解绑该基线并继续修改架构？" % message,
                ):
                    return
                try:
                    meta = profile_mod.update_architectures(
                        self.state,
                        self.profile_name,
                        parse_arch_list(arch_text),
                        allow_unbind=True,
                    )
                except KylinPkgError as exc2:
                    widgets_mod.show_error(self, "架构修改失败", str(exc2))
                    return
            self.arch_edit.setText(
                ",".join(str(a) for a in meta.get("architectures") or [])
            )
            self.app.refresh_profiles(select=self.profile_name)
            changed = True
            warn_text = "；".join(meta.get("warnings") or [])
            arch_joined = ",".join(str(a) for a in meta.get("architectures") or [])
            self._set_status_text(
                "目标架构已更新为 %s%s"
                % (arch_joined, ("；" + warn_text) if warn_text else "")
            )
            self.app._append_log(
                "profile %s 目标架构改为 %s" % (self.profile_name, arch_joined)
            )
        self.info_label.setText(
            logic_mod.profile_info_line(self.state, self.profile_name)
        )
        self._update_title()
        if not changed:
            self._set_status_text("配置信息没有变化")

    def do_clear_cache(self) -> None:
        name = self.profile_name
        if not widgets_mod.ask_yes_no(
            self,
            "清空隔离缓存",
            "清空 profile %s 的隔离 apt 索引与包缓存？\n"
            "配置和基线不受影响，下次解析会重新抓取索引。" % name,
        ):
            return
        try:
            freed = self.state.clear_cache(name)
        except OSError as exc:
            widgets_mod.show_error(self, "清理失败", str(exc))
            return
        self._set_status_text("已清空隔离缓存，释放 %s" % human_size(freed))
        self.app._append_log(
            "已清空 profile %s 的隔离缓存：%s" % (name, human_size(freed))
        )

    def close_editor(self) -> None:
        if self.dirty:
            if not widgets_mod.ask_yes_no(
                self, "未保存", "当前文件有未保存修改，确定关闭？"
            ):
                return
        self.accept()

    def closeEvent(self, event) -> None:
        if self.dirty:
            if not widgets_mod.ask_yes_no(
                self, "未保存", "当前文件有未保存修改，确定关闭？"
            ):
                event.ignore()
                return
        event.accept()

