# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""kylinpkg 图形界面主窗口（PyQt5）。

界面只做三件事：
1. 导入/管理 apt 源配置 profile；
2. 导入/管理 dpkg status 基线 baseline；
3. 选择 profile + baseline，解析并下载软件包及其依赖。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import traceback
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from PyQt5.QtCore import QObject, QSettings, Qt, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QActionGroup,
    QApplication,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QShortcut,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from .. import baseline as baseline_mod
from .. import bundle as bundle_mod
from .. import downloader
from .. import history as history_mod
from .. import profile as profile_mod
from .. import resolver
from ..arch import detect_system_archs, parse_arch_list
from ..config import State
from ..util import CancelToken, KylinPkgError, OperationCancelled, human_size
from . import logic as logic_mod
from . import widgets as widgets_mod
from .dialogs.arch_picker import ask_arch
from .dialogs.baseline_import import BaselineImportDialog
from .dialogs.baseline_viewer import BaselineViewerDialog
from .dialogs.bundle_import import BundleImportDialog
from .dialogs.history import HistoryDialog
from .dialogs.package_search import PackageSearchDialog
from .dialogs.preset import PresetDialog
from .dialogs.profile_editor import ProfileEditorDialog
from .dialogs.profile_import import ProfileImportDialog
from .dialogs.version_picker import VersionPickerDialog
from .logic import (
    AUTO_ARCH_LABEL,
    FULL_LABEL,
    NO_BIND_LABEL,
    arch_label,
    arch_labels,
    arch_value,
    match_search,
)
from . import theme as theme_mod
from .widgets import (
    Card,
    DataTable,
    LogView,
    SearchBox,
    danger_button,
    field_label,
    primary_button,
)


class _TaskBridge(QObject):
    """后台线程 → 主线程的信号桥。"""

    log_message = pyqtSignal(str)
    done = pyqtSignal(object)
    callback_ready = pyqtSignal(object)
    cancelled = pyqtSignal()
    error = pyqtSignal(str)


class MainWindow(QMainWindow):
    log_requested = pyqtSignal(str)

    def __init__(self, state: State):
        super().__init__()
        self.state = state
        self.busy = False
        self._refreshing = False
        self._output_auto = True
        self._cancel_token: Optional[CancelToken] = None
        self._action_widgets: List[QWidget] = []
        self._task_bridge: Optional[_TaskBridge] = None
        self._task_callback: Optional[Callable[[object], None]] = None
        self.status_text = "就绪"
        self._settings_enabled = (
            os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and not os.environ.get("KYLINPKG_GUI_NO_SETTINGS")
        )
        self._theme = theme_mod.current_theme()
        self._theme_actions: Dict[str, object] = {}

        self.setWindowTitle("kylinpkg - 麒麟 deb 离线下载器")
        self.resize(1180, 840)
        icon = theme_mod.build_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)

        self.log_requested.connect(self._append_log)
        self._build_ui()
        self._build_menu()
        self.refresh_all()
        # 最小高度取布局真正需要的高度，避免窗口被压扁时卡片内控件重叠。
        self.setMinimumSize(980, max(640, self.minimumSizeHint().height()))
        self._restore_settings()

    # -------------------------------------------------------------- UI 构建
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 10, 12, 8)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("kylinpkg · 麒麟 deb 离线下载器")
        title.setObjectName("AppTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.theme_btn = QPushButton(self._theme_button_text())
        self.theme_btn.clicked.connect(lambda _checked=False: self._toggle_theme())
        header.addWidget(self.theme_btn)
        self._sync_theme_controls()
        for text, callback in (
            ("刷新列表", self._refresh_if_idle),
            ("导入其他主机配置", self._bundle_import_dialog),
            ("清理缓存", self._clear_cache),
            ("任务记录", self._history_dialog),
        ):
            button = QPushButton(text)
            button.clicked.connect(lambda _checked=False, cb=callback: cb())
            header.addWidget(button)
            self._action_widgets.append(button)
        root.addLayout(header)

        self.main_splitter = QSplitter(Qt.Vertical)
        self.main_splitter.setChildrenCollapsible(False)
        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(10)
        sources_row = QHBoxLayout()
        sources_row.setSpacing(10)
        self.profile_card = self._build_profile_card()
        self.baseline_card = self._build_baseline_card()
        sources_row.addWidget(self.profile_card, 1)
        sources_row.addWidget(self.baseline_card, 1)
        top_layout.addLayout(sources_row)
        self.params_card = self._build_params_card()
        top_layout.addWidget(self.params_card)
        self.main_splitter.addWidget(top)
        self.main_splitter.addWidget(self._build_log_card())
        self.main_splitter.setStretchFactor(0, 5)
        self.main_splitter.setStretchFactor(1, 2)
        self.main_splitter.setSizes([640, 220])
        root.addWidget(self.main_splitter, 1)

        self._build_status_bar()

        self.shortcut_refresh = QShortcut(QKeySequence(Qt.Key_F5), self)
        self.shortcut_refresh.activated.connect(self._refresh_if_idle)

    def _build_profile_card(self) -> Card:
        card = Card("apt 源配置（profile）")
        self.profile_search = SearchBox("搜索名称 / 架构")
        self.profile_search.textChanged.connect(lambda _text: self.refresh_profiles())
        card.add_widget(self.profile_search)

        self.profile_table = DataTable(
            [
                ("名称", 150, True),
                ("架构", 84, False),
                ("默认基线", 120, False),
                ("源条数", 58, False),
            ]
        )
        self.profile_table.setMinimumHeight(80)
        self.profile_table.itemSelectionChanged.connect(self._on_profile_select)
        card.add_widget(self.profile_table, 1)

        row = QHBoxLayout()
        row.setSpacing(6)
        for text, callback in (
            ("从预设创建", self._preset_dialog),
            ("从本机导入", self._quick_import_profile_system),
            ("编辑源配置", self._profile_editor_dialog),
        ):
            button = QPushButton(text)
            button.clicked.connect(lambda _checked=False, cb=callback: cb())
            row.addWidget(button)
            self._action_widgets.append(button)
        self.more_btn = QPushButton("更多")
        more_menu = QMenu(self.more_btn)
        action_import = more_menu.addAction("导入源配置")
        action_import.triggered.connect(
            lambda _checked=False: self._profile_import_dialog()
        )
        action_rootfs = more_menu.addAction("从 rootfs 导入")
        action_rootfs.triggered.connect(
            lambda _checked=False: self._quick_import_profile_rootfs()
        )
        self.more_btn.setMenu(more_menu)
        row.addWidget(self.more_btn)
        self._action_widgets.append(self.more_btn)
        profile_delete_btn = danger_button("删除")
        profile_delete_btn.clicked.connect(lambda: self._delete_profile())
        row.addWidget(profile_delete_btn)
        self._action_widgets.append(profile_delete_btn)
        row.addStretch(1)
        card.add_layout(row)
        return card

    def _build_baseline_card(self) -> Card:
        card = Card("dpkg 初始状态（baseline）")
        self.baseline_search = SearchBox("搜索名称 / 内核 / 来源")
        self.baseline_search.textChanged.connect(lambda _text: self.refresh_baselines())
        card.add_widget(self.baseline_search)

        self.baseline_table = DataTable(
            [
                ("名称", 140, True),
                ("架构", 76, False),
                ("内核", 130, False),
                ("来源", 62, False),
            ]
        )
        self.baseline_table.setMinimumHeight(80)
        self.baseline_table.itemSelectionChanged.connect(self._on_baseline_select)
        self.baseline_table.cellDoubleClicked.connect(
            lambda _row, _col: self._baseline_viewer_dialog()
        )
        card.add_widget(self.baseline_table, 1)

        row = QHBoxLayout()
        row.setSpacing(6)
        for text, callback in (
            ("查看包信息", self._baseline_viewer_dialog),
            ("导入 status 文件", self._baseline_import_dialog),
            ("从本机导入", self._quick_import_baseline_system),
        ):
            button = QPushButton(text)
            button.clicked.connect(lambda _checked=False, cb=callback: cb())
            row.addWidget(button)
            self._action_widgets.append(button)
        baseline_delete_btn = danger_button("删除")
        baseline_delete_btn.clicked.connect(lambda: self._delete_baseline())
        row.addWidget(baseline_delete_btn)
        self._action_widgets.append(baseline_delete_btn)
        row.addStretch(1)
        card.add_layout(row)
        return card

    def _build_params_card(self) -> Card:
        card = Card("下载参数")
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)

        grid.addWidget(field_label("源配置"), 0, 0)
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(200)
        self.profile_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.profile_combo.setMinimumContentsLength(16)
        self.profile_combo.currentIndexChanged.connect(
            lambda _index: self._on_profile_combo()
        )
        grid.addWidget(self.profile_combo, 0, 1)

        grid.addWidget(field_label("基线"), 0, 2)
        self.baseline_combo = QComboBox()
        self.baseline_combo.setMinimumWidth(220)
        self.baseline_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.baseline_combo.setMinimumContentsLength(18)
        self.baseline_combo.addItem(FULL_LABEL)
        self.baseline_combo.currentIndexChanged.connect(
            lambda _index: self._on_baseline_combo()
        )
        grid.addWidget(self.baseline_combo, 0, 3)

        grid.addWidget(field_label("架构"), 1, 0)
        self.arch_combo = QComboBox()
        self.arch_combo.addItems(arch_labels())
        self.arch_combo.setMinimumWidth(180)
        self.arch_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.arch_combo.setMinimumContentsLength(14)
        self.arch_combo.currentIndexChanged.connect(
            lambda _index: self._on_arch_combo()
        )
        grid.addWidget(self.arch_combo, 1, 1)

        grid.addWidget(field_label("软件包"), 1, 2)
        pkg_row = QHBoxLayout()
        pkg_row.setSpacing(6)
        self.packages_edit = QLineEdit()
        self.packages_edit.setPlaceholderText(
            "包名，空格或逗号分隔；可用 包名=版本 指定版本"
        )
        pkg_row.addWidget(self.packages_edit, 1)
        self.search_btn = QPushButton("搜索包名")
        self.search_btn.clicked.connect(lambda: self._search_packages())
        pkg_row.addWidget(self.search_btn)
        self._action_widgets.append(self.search_btn)
        self.version_btn = QPushButton("选择版本")
        self.version_btn.clicked.connect(lambda: self._open_version_picker())
        pkg_row.addWidget(self.version_btn)
        self._action_widgets.append(self.version_btn)
        grid.addLayout(pkg_row, 1, 3)

        grid.addWidget(field_label("输出目录"), 2, 0)
        out_row = QHBoxLayout()
        out_row.setSpacing(6)
        self.output_edit = QLineEdit()
        self.output_edit.textEdited.connect(self._on_output_edited)
        out_row.addWidget(self.output_edit, 1)
        auto_btn = QPushButton("自动命名")
        auto_btn.clicked.connect(lambda: self._on_auto_output())
        browse_btn = QPushButton("浏览")
        browse_btn.clicked.connect(lambda: self._browse_output())
        open_btn = QPushButton("打开")
        open_btn.clicked.connect(lambda: self._open_output_dir())
        out_row.addWidget(auto_btn)
        out_row.addWidget(browse_btn)
        out_row.addWidget(open_btn)
        grid.addLayout(out_row, 2, 1, 1, 3)

        options = QHBoxLayout()
        options.setSpacing(14)
        self.deps_check = QCheckBox("下载依赖（取消后仅当前包）")
        self.deps_check.setChecked(True)
        self.recommends_check = QCheckBox("包含推荐依赖")
        self.recommends_check.setChecked(True)
        self.repo_check = QCheckBox("下载后生成离线 apt 源")
        self.repo_check.setChecked(True)
        self.merge_check = QCheckBox("追加到现有目录")
        self.force_check = QCheckBox("覆盖已有输出")
        self.force_update_check = QCheckBox("强制刷新索引")
        for check in (
            self.deps_check,
            self.recommends_check,
            self.repo_check,
            self.merge_check,
            self.force_check,
            self.force_update_check,
        ):
            options.addWidget(check)
        options.addStretch(1)
        grid.addLayout(options, 3, 0, 1, 4)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addStretch(1)
        self.resolve_btn = QPushButton("解析计划")
        self.resolve_btn.clicked.connect(lambda: self._on_resolve())
        actions.addWidget(self.resolve_btn)
        self.download_btn = primary_button("下载")
        self.download_btn.clicked.connect(lambda: self._on_download())
        actions.addWidget(self.download_btn)
        self.cancel_btn = QPushButton("中断")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(lambda: self._cancel_task())
        actions.addWidget(self.cancel_btn)
        self._action_widgets.extend([self.resolve_btn, self.download_btn])
        grid.addLayout(actions, 4, 0, 1, 4)

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        card.add_layout(grid)

        self.repo_check.toggled.connect(lambda _checked: self._on_repo_toggle())
        self._on_repo_toggle()
        return card

    def _build_log_card(self) -> Card:
        card = Card("计划 / 日志")
        self.open_output_btn = QPushButton("打开输出目录")
        self.open_output_btn.clicked.connect(lambda: self._open_output_dir())
        self.clear_log_btn = QPushButton("清空日志")
        self.clear_log_btn.clicked.connect(lambda: self._clear_log())
        if card.header_layout is not None:
            card.header_layout.addWidget(self.open_output_btn)
            card.header_layout.addWidget(self.clear_log_btn)
        self.log_view = LogView()
        self.log_view.setMinimumHeight(56)
        card.add_widget(self.log_view, 1)
        return card

    def _build_status_bar(self) -> None:
        bar = QStatusBar(self)
        self.setStatusBar(bar)
        self.status_label = QLabel("就绪")
        bar.addWidget(self.status_label, 1)
        self.state_hint = QLabel(
            "隔离 apt root，不改本机；状态目录：%s" % self.state.root
        )
        self.state_hint.setObjectName("StatusHint")
        bar.addPermanentWidget(self.state_hint)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(160)
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        bar.addPermanentWidget(self.progress)

    def _build_menu(self) -> None:
        menubar = self.menuBar()
        file_menu = menubar.addMenu("文件")
        action_state = file_menu.addAction("打开状态目录")
        action_state.triggered.connect(lambda _checked=False: self._open_state_dir())
        action_cache = file_menu.addAction("清理缓存")
        action_cache.triggered.connect(lambda _checked=False: self._clear_cache())
        file_menu.addSeparator()
        action_quit = file_menu.addAction("退出")
        action_quit.triggered.connect(lambda _checked=False: self.close())
        view_menu = menubar.addMenu("外观")
        self._theme_group = QActionGroup(self)
        self._theme_group.setExclusive(True)
        self._theme_actions = {}
        for mode in (theme_mod.THEME_DARK, theme_mod.THEME_LIGHT):
            action = view_menu.addAction(theme_mod.theme_label(mode))
            action.setCheckable(True)
            action.setChecked(self._theme == mode)
            action.triggered.connect(
                lambda _checked=False, chosen=mode: self.set_theme(chosen)
            )
            self._theme_group.addAction(action)
            self._theme_actions[mode] = action
        help_menu = menubar.addMenu("帮助")
        action_manual = help_menu.addAction("使用手册")
        action_manual.triggered.connect(lambda _checked=False: self._open_manual())
        action_about = help_menu.addAction("关于")
        action_about.triggered.connect(lambda _checked=False: self._show_about())

    # ------------------------------------------------------------ 刷新列表
    def refresh_all(
        self,
        select_profile: Optional[str] = None,
        select_baseline: Optional[str] = None,
    ) -> None:
        # 先刷新基线，再刷新 profile；profile 的默认 baseline 需要知道当前可选基线。
        self.refresh_baselines(select_baseline)
        self.refresh_profiles(select_profile)

    def refresh_profiles(self, select: Optional[str] = None) -> None:
        self._refreshing = True
        try:
            current = select or self.profile_combo.currentText().strip()
            if not current:
                current = self.profile_table.selected_id() or ""
            filter_text = self.profile_search.text().strip()
            rows = []
            names: List[str] = []
            for meta in profile_mod.list_profiles(self.state):
                name = str(meta.get("name") or "")
                if not name:
                    continue
                names.append(name)
                arch_text = ",".join(meta.get("architectures") or [])
                if not match_search(
                    filter_text, name, arch_text, meta.get("baseline") or "全量"
                ):
                    continue
                rows.append(
                    (
                        name,
                        (
                            name,
                            arch_text,
                            meta.get("baseline") or "全量",
                            len(meta.get("sources_summary") or []),
                        ),
                    )
                )
            self.profile_table.set_rows(rows)

            self.profile_combo.blockSignals(True)
            try:
                self.profile_combo.clear()
                self.profile_combo.addItems(names)
                if names:
                    chosen = current if current in names else names[0]
                    self.profile_combo.setCurrentText(chosen)
                    if chosen in self.profile_table.rows():
                        self.profile_table.select_id(chosen)
                    else:
                        self.profile_table.clear_selection()
                else:
                    self.profile_combo.setCurrentIndex(-1)
            finally:
                self.profile_combo.blockSignals(False)
        finally:
            self._refreshing = False
        if self.profile_table.rows():
            self._on_profile_select()
        elif names:
            self._set_status("没有匹配的 profile")
        else:
            self._set_status("还没有 apt 源配置，请先导入")

    def _sync_profile_combo(self, name: str) -> None:
        """把顶部 profile 下拉框切到指定名称（改名后保持下载页使用新名）。"""
        items = [
            self.profile_combo.itemText(index)
            for index in range(self.profile_combo.count())
        ]
        self.profile_combo.blockSignals(True)
        try:
            if name and name not in items:
                self.profile_combo.addItem(name)
            self.profile_combo.setCurrentText(name)
        finally:
            self.profile_combo.blockSignals(False)
        self._on_profile_select()

    def refresh_baselines(self, select: Optional[str] = None) -> None:
        self._refreshing = True
        try:
            current = select or self.baseline_combo.currentText().strip()
            filter_text = self.baseline_search.text().strip()
            rows = []
            names: List[str] = []
            for meta in baseline_mod.list_baselines(self.state):
                name = str(meta.get("name") or "")
                if not name:
                    continue
                names.append(name)
                origin = meta.get("origin") or {}
                arch_text = ",".join(meta.get("architectures") or [])
                if not match_search(
                    filter_text,
                    name,
                    arch_text,
                    meta.get("kernel_version", "-"),
                    origin.get("kind", "-"),
                ):
                    continue
                meta = baseline_mod.ensure_kernel_info(self.state, meta)
                rows.append(
                    (
                        name,
                        (
                            name,
                            arch_text,
                            meta.get("kernel_version", "-"),
                            origin.get("kind", "-"),
                        ),
                    )
                )
            self.baseline_table.set_rows(rows)
            values = [FULL_LABEL] + names
            self.baseline_combo.blockSignals(True)
            try:
                self.baseline_combo.clear()
                self.baseline_combo.addItems(values)
                if select and select in names:
                    if select in self.baseline_table.rows():
                        self.baseline_table.select_id(select)
                    self.baseline_combo.setCurrentText(select)
                elif current not in values:
                    self.baseline_combo.setCurrentText(FULL_LABEL)
                else:
                    self.baseline_combo.setCurrentText(current)
            finally:
                self.baseline_combo.blockSignals(False)
        finally:
            self._refreshing = False

    # ----------------------------------------------------------- 选择与参数
    def _on_output_edited(self, _text: str) -> None:
        self._output_auto = False

    def _set_arch_value(self, value: str) -> None:
        label = arch_label(value)
        items = [
            self.arch_combo.itemText(index)
            for index in range(self.arch_combo.count())
        ]
        if label and label not in items:
            self.arch_combo.addItem(label)
        self.arch_combo.blockSignals(True)
        try:
            self.arch_combo.setCurrentText(label)
        finally:
            self.arch_combo.blockSignals(False)

    def _current_arch_value(self) -> str:
        return arch_value(self.arch_combo.currentText())

    def _refresh_if_idle(self) -> None:
        if not self.busy:
            self.refresh_all()

    def _on_profile_combo(self) -> None:
        if self._refreshing:
            return
        name = self.profile_combo.currentText().strip()
        if name and name in self.profile_table.rows():
            self.profile_table.select_id(name)

    def _on_profile_select(self) -> None:
        if self._refreshing:
            return
        name = self.profile_table.selected_id() or self.profile_combo.currentText().strip()
        if not name:
            return
        if self.profile_combo.currentText() != name:
            items = [
                self.profile_combo.itemText(index)
                for index in range(self.profile_combo.count())
            ]
            self.profile_combo.blockSignals(True)
            try:
                if name not in items:
                    self.profile_combo.addItem(name)
                self.profile_combo.setCurrentText(name)
            finally:
                self.profile_combo.blockSignals(False)
        try:
            meta = profile_mod.load_profile(self.state, name)
        except KylinPkgError as exc:
            self._set_status(str(exc))
            return
        self._set_arch_value(",".join(meta.get("architectures") or []))
        baseline = meta.get("baseline") or FULL_LABEL
        values = [
            self.baseline_combo.itemText(index)
            for index in range(self.baseline_combo.count())
        ]
        if baseline != FULL_LABEL and baseline not in values:
            baseline = FULL_LABEL
        self.baseline_combo.blockSignals(True)
        try:
            self.baseline_combo.setCurrentText(str(baseline))
        finally:
            self.baseline_combo.blockSignals(False)
        if baseline != FULL_LABEL and baseline in self.baseline_table.rows():
            self.baseline_table.select_id(str(baseline))
        elif self.baseline_table.selected_id():
            self.baseline_table.clear_selection()
        if self._output_auto:
            self.output_edit.setText(self._default_output(name, meta))
        self._set_status(
            "已选择 profile %s（%s，%d 条源）"
            % (
                name,
                ",".join(meta.get("architectures") or []),
                len(meta.get("sources_summary") or []),
            )
        )

    def _on_baseline_select(self) -> None:
        if self._refreshing:
            return
        name = self.baseline_table.selected_id()
        if name:
            self.baseline_combo.blockSignals(True)
            try:
                self.baseline_combo.setCurrentText(name)
            finally:
                self.baseline_combo.blockSignals(False)
            self._set_status("已选择 baseline %s" % name)

    def _on_baseline_combo(self) -> None:
        if self._refreshing:
            return
        name = self.baseline_combo.currentText().strip()
        if name and name != FULL_LABEL and name in self.baseline_table.rows():
            self.baseline_table.select_id(name)
        elif self.baseline_table.selected_id():
            self.baseline_table.clear_selection()

    def _on_arch_combo(self) -> None:
        if self._refreshing or not self._output_auto:
            return
        profile = self._current_profile()
        if profile:
            self.output_edit.setText(self._default_output(profile))

    def _current_profile(self) -> str:
        return self.profile_table.selected_id() or self.profile_combo.currentText().strip()

    def _default_output(
        self, profile: str, meta: Optional[Dict[str, object]] = None
    ) -> str:
        return logic_mod.default_output(
            self.state, profile, self._current_arch_value(), meta
        )

    def _on_auto_output(self) -> None:
        profile = self._current_profile()
        if not profile:
            widgets_mod.show_warning(self, "自动命名", "请先选择 apt 源配置")
            return
        packages = logic_mod.split_packages(self.packages_edit.text())
        base = self._default_output(profile)
        self.output_edit.setText(logic_mod.auto_output_name(base, packages))
        self._output_auto = True
        self._set_status("已按源配置 + 软件包 + 架构自动命名输出目录")

    def _on_repo_toggle(self, *_args) -> None:
        if not hasattr(self, "merge_check"):
            return
        if self.repo_check.isChecked():
            self.merge_check.setEnabled(True)
        else:
            self.merge_check.setChecked(False)
            self.merge_check.setEnabled(False)

    def _browse_output(self) -> None:
        chosen = widgets_mod.pick_dir(
            self, "选择输出目录", initialdir=Path.cwd()
        )
        if chosen:
            self.output_edit.setText(chosen)
            self._output_auto = False

    # ----------------------------------------------------------- 删除 / 杂项
    def _delete_profile(self) -> None:
        name = self._current_profile()
        if not name:
            widgets_mod.show_info(self, "提示", "请先选择一个 apt 源配置")
            return
        if not widgets_mod.ask_yes_no(
            self,
            "删除 profile",
            "删除 profile %s？\n它的隔离索引也会被清理。" % name,
        ):
            return
        try:
            profile_mod.remove_profile(self.state, name, purge_roots=True)
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "删除失败", str(exc))
            return
        self.refresh_all()
        self._append_log("已删除 profile：%s" % name)

    def _delete_baseline(self) -> None:
        name = self.baseline_table.selected_id()
        if not name:
            widgets_mod.show_info(self, "提示", "请先选择一个 baseline")
            return
        refs = [
            str(item.get("name"))
            for item in profile_mod.list_profiles(self.state)
            if item.get("baseline") == name
        ]
        message = "删除 baseline %s？" % name
        if refs:
            message += (
                "\n以下 profile 正在引用它：%s\n删除后这些 profile 需要重新绑定。"
                % ", ".join(refs)
            )
        if not widgets_mod.ask_yes_no(self, "删除 baseline", message):
            return
        try:
            baseline_mod.remove_baseline(self.state, name)
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "删除失败", str(exc))
            return
        self.refresh_baselines()
        self._append_log("已删除 baseline：%s" % name)

    def _clear_cache(self) -> None:
        size = self.state.cache_size()
        if size <= 0:
            widgets_mod.show_info(self, "清理缓存", "没有可清理的缓存。")
            return
        if not widgets_mod.ask_yes_no(
            self,
            "清理缓存",
            "将删除隔离 apt 索引和包缓存（%s）。\n"
            "不会删除 profile、baseline 和已下载结果。\n"
            "下次解析会自动重建索引。" % human_size(size),
        ):
            return
        try:
            freed = self.state.clear_cache()
        except OSError as exc:
            widgets_mod.show_error(self, "清理失败", str(exc))
            return
        self._append_log("已清理缓存，释放 %s" % human_size(freed))
        self._set_status("缓存已清理：%s" % human_size(freed))

    def _open_output_dir(self) -> None:
        text = self.output_edit.text().strip()
        if not text:
            profile = self._current_profile()
            if not profile:
                widgets_mod.show_info(self, "提示", "请先选择 apt 源配置")
                return
            text = self._default_output(profile)
        path = Path(text).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            widgets_mod.show_error(self, "打开失败", str(exc))
            return
        self._open_path(path, "输出目录")

    def _open_state_dir(self) -> None:
        self._open_path(self.state.root, "状态目录")

    def _open_path(self, path: Path, title: str) -> None:
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen(
                [opener, str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            widgets_mod.show_info(self, title, str(path))

    # ------------------------------------------------------------ 手册 / 资料
    def _locate_manual(self) -> Optional[Path]:
        """定位使用手册 PDF：源码运行在仓库根 docs/，deb 安装在 /opt/kylinpkg/docs/。"""
        candidates = [
            Path(__file__).resolve().parents[2] / "docs" / "kylinpkg-manual.pdf",
            Path("/opt/kylinpkg/docs/kylinpkg-manual.pdf"),
        ]
        for path in candidates:
            if path.is_file():
                return path
        return None

    def _open_manual(self) -> None:
        manual = self._locate_manual()
        if manual is None:
            widgets_mod.show_error(
                self,
                "未找到使用手册",
                "未找到内置的使用手册 PDF。\n"
                "请从安装目录 /opt/kylinpkg/docs 获取，或在源码目录执行：\n"
                "python3 packaging/build-doc-pdf.py",
            )
            return
        self._open_path(manual, "使用手册")

    def _locate_collector_asset(self, name: str) -> Optional[Path]:
        """定位收集脚本/使用手册：deb 安装在 /opt/kylinpkg，源码运行在仓库根目录。"""
        candidates = [
            Path(__file__).resolve().parents[2] / "collector" / name,
            Path("/opt/kylinpkg/collector") / name,
        ]
        for path in candidates:
            if path.is_file():
                return path
        return None

    def _save_collector_asset(
        self, asset_name: str, default_name: str, parent: Optional[QWidget]
    ) -> None:
        """把内置的收集脚本/使用手册另存到用户选择的位置。"""
        source = self._locate_collector_asset(asset_name)
        if source is None:
            widgets_mod.show_error(
                parent,
                "文件缺失",
                "未找到内置的 %s。\n请从安装目录 /opt/kylinpkg/collector 获取。"
                % asset_name,
            )
            return
        target = widgets_mod.save_file(
            parent,
            "保存%s" % default_name,
            initialfile=default_name,
            defaultextension=source.suffix,
        )
        if not target:
            return
        try:
            shutil.copyfile(source, target)
        except OSError as exc:
            widgets_mod.show_error(parent, "保存失败", str(exc))
            return
        if source.suffix == ".sh":
            try:
                Path(target).chmod(0o755)
            except OSError:
                pass
        self._append_log("已导出收集脚本资料：%s" % target)
        widgets_mod.show_info(parent, "保存成功", "已保存到：\n%s" % target)

    def _show_about(self) -> None:
        widgets_mod.show_info(
            self,
            "关于 kylinpkg",
            "kylinpkg %s\n\n"
            "多源、多架构 deb 包与依赖离线下载器。\n"
            "所有 apt 操作在隔离 root 中进行，不修改本机 /etc/apt 与 /var/lib/dpkg。\n\n"
            "CLI: bin/kylinpkg\nGUI: bin/kylinpkg-gui\n\n"
            "许可：MIT，Copyright (c) 2026 mohao\n"
            "本项目是独立的第三方工具，不是麒麟软件有限公司的官方产品。\n"
            "“麒麟”“Kylin”商标归各自权利人所有，本项目仅作描述性使用。"
            % __version__,
        )

    # ------------------------------------------------------------ 状态 / 日志
    def _set_status(self, text: str) -> None:
        self.status_text = str(text)
        if hasattr(self, "status_label"):
            self.status_label.setText(str(text))

    def _log(self, text: str) -> None:
        self.log_requested.emit(str(text))

    def _append_log(self, text: str) -> None:
        if not text:
            return
        self.log_view.append_log(text)

    def _clear_log(self) -> None:
        self.log_view.clear_log()

    # ------------------------------------------------------------ 后台任务
    def _start_task(
        self,
        work: Callable[[], object],
        label: str,
        token: Optional[CancelToken] = None,
        on_success: Optional[Callable[[object], None]] = None,
    ) -> None:
        if self.busy:
            return
        self._cancel_token = token
        self._set_busy(True, "%s中（可点中断）" % label)
        self._append_log("=" * 72)

        bridge = _TaskBridge(self)
        bridge.log_message.connect(self._append_log)
        bridge.done.connect(self._on_task_done)
        bridge.callback_ready.connect(self._on_task_callback)
        bridge.cancelled.connect(self._on_task_cancelled)
        bridge.error.connect(self._on_task_error)
        self._task_bridge = bridge
        self._task_callback = on_success

        def runner() -> None:
            try:
                result = work()
            except OperationCancelled:
                bridge.cancelled.emit()
            except KylinPkgError as exc:
                bridge.error.emit(str(exc))
            except Exception:
                bridge.error.emit(traceback.format_exc())
            else:
                if on_success is not None:
                    bridge.callback_ready.emit(result)
                else:
                    bridge.done.emit(result)

        threading.Thread(target=runner, daemon=True).start()

    def _cancel_task(self) -> None:
        token = self._cancel_token
        if not self.busy or token is None:
            return
        token.cancel()
        self._set_status("正在中断")
        self._append_log("请求中断当前操作")
        self.cancel_btn.setEnabled(False)

    def _on_task_done(self, payload: object) -> None:
        text = "" if payload is None else str(payload)
        self._set_busy(False, text or "完成")
        self._append_log(text)

    def _on_task_callback(self, result: object) -> None:
        callback = self._task_callback
        self._task_callback = None
        self._set_busy(False, "完成")
        if callback is None:
            return
        try:
            callback(result)
        except KylinPkgError as exc:
            self._append_log("错误：%s" % exc)
            widgets_mod.show_error(self, "操作失败", str(exc))
        except Exception:
            detail = traceback.format_exc()
            self._append_log("错误：%s" % detail)
            widgets_mod.show_error(self, "操作失败", detail)

    def _on_task_cancelled(self) -> None:
        self._set_busy(False, "已中断")
        self._append_log("操作已中断")
        self._append_log("已下载的部分文件会保留，可再次点击下载继续/重试。")

    def _on_task_error(self, payload: str) -> None:
        self._set_busy(False, "操作失败")
        self._append_log("错误：%s" % payload)
        widgets_mod.show_error(self, "操作失败", payload)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        for widget in self._action_widgets:
            widget.setEnabled(not busy)
        if busy:
            self.progress.setRange(0, 0)
            self._set_status(text or "处理中")
            self.cancel_btn.setEnabled(self._cancel_token is not None)
        else:
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self._set_status(text or "就绪")
            self._cancel_token = None
            self.cancel_btn.setEnabled(False)

    # ------------------------------------------------------------ 解析 / 下载
    def _log_plans(self, plans) -> Dict[str, int]:
        if len(plans) == 1:
            self._log(resolver.format_plan(plans[0]))
        else:
            for index, plan in enumerate(plans, 1):
                self._log(
                    "===== 请求组 %d：%s ====="
                    % (index, " ".join(plan.requested))
                )
                self._log(resolver.format_plan(plan))
            totals = resolver.plan_totals(plans)
            self._log(
                "合并去重后：%d 个包，%s"
                % (totals["count"], human_size(totals["bytes"]))
            )
            return totals
        return resolver.plan_totals(plans)

    def _current_archs(self):
        arch_text = self._current_arch_value()
        return parse_arch_list(arch_text) if arch_text else None

    def _current_baseline(self) -> str:
        label = self.baseline_combo.currentText().strip()
        if not label or label == FULL_LABEL:
            return baseline_mod.RESERVED_EMPTY
        return label

    def _collect_params(self) -> Dict[str, object]:
        profile = self._current_profile()
        if not profile:
            raise KylinPkgError("请先选择 apt 源配置")
        packages = logic_mod.split_packages(self.packages_edit.text())
        if not packages:
            raise KylinPkgError("请输入要下载的软件包名")
        arch_text = self._current_arch_value()
        architectures = parse_arch_list(arch_text) if arch_text else None
        baseline_label = self.baseline_combo.currentText().strip()
        if not baseline_label or baseline_label == FULL_LABEL:
            baseline = baseline_mod.RESERVED_EMPTY
        else:
            baseline = baseline_label
        output_text = self.output_edit.text().strip()
        if not output_text:
            output_text = self._default_output(profile)
            self.output_edit.setText(output_text)
            self._output_auto = True
        return {
            "profile": profile,
            "packages": packages,
            "architectures": architectures,
            "baseline": baseline,
            "recommends": bool(self.recommends_check.isChecked()),
            "with_dependencies": bool(self.deps_check.isChecked()),
            "make_repo": bool(self.repo_check.isChecked()),
            "merge": bool(self.merge_check.isChecked()) and bool(self.repo_check.isChecked()),
            "force": bool(self.force_check.isChecked()),
            "force_update": bool(self.force_update_check.isChecked()),
            "output": Path(output_text).expanduser(),
        }

    def _on_resolve(self) -> None:
        try:
            params = self._collect_params()
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "参数错误", str(exc))
            return

        token = CancelToken()

        def work() -> str:
            self._log("开始解析：%s" % " ".join(params["packages"]))
            plans = resolver.resolve_specs(
                self.state,
                str(params["profile"]),
                params["packages"],
                architectures=params["architectures"],
                baseline_name=str(params["baseline"]),
                recommends=bool(params["recommends"]),
                force_update=bool(params["force_update"]),
                with_dependencies=bool(params["with_dependencies"]),
                cancel=token,
            )
            totals = self._log_plans(plans)
            return "解析完成：%d 个请求组，%d 个唯一包，%s" % (
                len(plans),
                totals["count"],
                human_size(totals["bytes"]),
            )

        self._start_task(work, "解析", token=token)

    def _on_download(self) -> None:
        try:
            params = self._collect_params()
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "参数错误", str(exc))
            return

        token = CancelToken()

        def work() -> str:
            self._log("开始解析：%s" % " ".join(params["packages"]))
            plans = resolver.resolve_specs(
                self.state,
                str(params["profile"]),
                params["packages"],
                architectures=params["architectures"],
                baseline_name=str(params["baseline"]),
                recommends=bool(params["recommends"]),
                force_update=bool(params["force_update"]),
                with_dependencies=bool(params["with_dependencies"]),
                cancel=token,
            )
            totals = self._log_plans(plans)
            if totals["count"] == 0:
                return "无需下载：请求的包已由基线满足"
            output = Path(params["output"])
            self._log("输出目录：%s" % output)
            self._log(
                "正在下载 %d 个唯一包（约 %s），请稍候"
                % (totals["count"], human_size(totals["bytes"]))
            )
            if len(plans) == 1:
                result = downloader.download(
                    self.state,
                    plans[0],
                    output,
                    force=bool(params["force"]),
                    make_repo=bool(params["make_repo"]),
                    cancel=token,
                    merge=bool(params["merge"]),
                )
            else:
                result = downloader.download_plans(
                    self.state,
                    plans,
                    output,
                    force=bool(params["force"]),
                    make_repo=bool(params["make_repo"]),
                    cancel=token,
                    merge=bool(params["merge"]),
                )
            if result.get("reused"):
                text = "已有完整结果且校验通过：%s" % output
            else:
                text = "下载完成：%s 个包，%s" % (
                    result.get("total", 0),
                    human_size(int(result.get("total_bytes", 0))),
                )
            if int(result.get("plans", 1)) > 1:
                text += "（%d 个版本/请求组）" % int(result.get("plans", 1))
            self._log("manifest：%s" % (output / "manifest.json"))
            if params["make_repo"] and (output / "sources.list").is_file():
                self._log("离线源：%s" % output)
                self._log("目标机 sources：%s" % (output / "sources.list"))
            for warning in result.get("warnings") or []:
                self._log("警告：%s" % warning)
            return text

        self._start_task(work, "下载", token=token)

    def _search_packages(self) -> None:
        profile_name = self._current_profile()
        if not profile_name:
            widgets_mod.show_info(self, "提示", "请先选择 apt 源配置")
            return
        keyword, ok = QInputDialog.getText(self, "搜索软件包", "包名关键字：")
        if not ok or not keyword.strip():
            return
        try:
            archs = self._current_archs()
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "参数错误", str(exc))
            return
        baseline = self._current_baseline()
        token = CancelToken()

        def work():
            return resolver.search_packages(
                self.state, profile_name, keyword, architectures=archs,
                baseline_name=baseline, cancel=token, limit=500,
            )

        self._start_task(work, "搜索包名", token=token, on_success=self._show_package_search)

    def _show_package_search(self, data: Dict[str, object]) -> None:
        if not data.get("packages"):
            widgets_mod.show_info(self, "提示", "没有匹配的软件包")
            return
        dialog = PackageSearchDialog(self, data)
        if dialog.exec_():
            current = [p for p in re.split(r"[\s,，]+", self.packages_edit.text()) if p]
            for name in dialog.selected_packages():
                if name not in current:
                    current.append(name)
            self.packages_edit.setText(" ".join(current))

    # ------------------------------------------------------------ 版本选择
    def _open_version_picker(self) -> None:
        profile_name = self._current_profile()
        if not profile_name:
            widgets_mod.show_info(self, "提示", "请先选择 apt 源配置")
            return
        tokens = self.packages_edit.text().split()
        if len(tokens) == 1 and "=" not in tokens[0]:
            package = tokens[0]
        else:
            initial = tokens[0].split("=", 1)[0] if tokens else ""
            text, ok = QInputDialog.getText(
                self,
                "选择版本",
                "软件包名（不含版本，可带 :架构）：",
                QLineEdit.Normal,
                initial,
            )
            if not ok or not text:
                return
            package = text
        package = package.strip()
        if not package:
            return
        try:
            archs = self._current_archs()
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "参数错误", str(exc))
            return
        baseline = self._current_baseline()
        token = CancelToken()

        def work():
            self._log(
                "查询版本：%s（%s）"
                % (package, ",".join(archs or []) or "按 profile")
            )
            return resolver.list_versions(
                self.state,
                profile_name,
                package,
                architectures=archs,
                baseline_name=baseline,
                cancel=token,
            )

        self._start_task(
            work, "查询版本", token=token, on_success=self._show_version_dialog
        )

    def _show_version_dialog(self, data: Dict[str, object]) -> None:
        package = str(data.get("package") or "")
        versions = list(data.get("versions") or [])
        if not versions:
            widgets_mod.show_info(self, "提示", "没有可用版本")
            return
        dialog = VersionPickerDialog(
            self, package, data, on_add=self._on_versions_added
        )
        dialog.exec_()

    def _on_versions_added(self, _specs_text: str, chosen: List[str]) -> None:
        package = chosen[0].split("=", 1)[0] if chosen else ""
        current = [
            token
            for token in self.packages_edit.text().split()
            if not (token == package and "=" not in token)
        ]
        for spec in chosen:
            if spec not in current:
                current.append(spec)
        self.packages_edit.setText(" ".join(current))
        self._append_log("已加入版本：" + " ".join(chosen))

    # ------------------------------------------------------------ 历史记录
    def _history_dialog(self) -> None:
        dialog = HistoryDialog(self, self, self.state)
        dialog.exec_()

    def _apply_history_params(self, entry: Dict[str, object]) -> None:
        """把一条历史任务的配置套用到当前下载参数（表单）。"""
        profile = str(entry.get("profile") or "")
        if profile:
            items = [
                self.profile_combo.itemText(index)
                for index in range(self.profile_combo.count())
            ]
            if profile not in items:
                raise KylinPkgError(
                    "profile %s 已不存在，无法套用；请先重新导入源配置" % profile
                )
            self.refresh_profiles(select=profile)
        baseline = entry.get("baseline")
        values = [
            self.baseline_combo.itemText(index)
            for index in range(self.baseline_combo.count())
        ]
        if baseline and baseline != baseline_mod.RESERVED_EMPTY and baseline in values:
            if str(baseline) in self.baseline_table.rows():
                self.baseline_table.select_id(str(baseline))
            else:
                self.baseline_combo.blockSignals(True)
                try:
                    self.baseline_combo.setCurrentText(str(baseline))
                finally:
                    self.baseline_combo.blockSignals(False)
        else:
            if baseline and baseline != baseline_mod.RESERVED_EMPTY:
                self._append_log(
                    "警告：baseline %s 已不存在，已改为全量闭包" % baseline
                )
            self.baseline_combo.blockSignals(True)
            try:
                self.baseline_combo.setCurrentText(FULL_LABEL)
            finally:
                self.baseline_combo.blockSignals(False)
            if self.baseline_table.selected_id():
                self.baseline_table.clear_selection()
        archs = ",".join(str(a) for a in entry.get("architectures") or [])
        if archs:
            self._set_arch_value(archs)
        packages = " ".join(str(s) for s in entry.get("requested") or [])
        if packages:
            self.packages_edit.setText(packages)
        output = str(entry.get("output") or "")
        if output:
            self.output_edit.setText(output)
            self._output_auto = False
        self.recommends_check.setChecked(bool(entry.get("recommends", True)))
        self.deps_check.setChecked(bool(entry.get("with_dependencies", True)))
        self.repo_check.setChecked(bool(entry.get("make_repo", False)))
        self._set_status("已套用任务 %s 的配置" % entry.get("id"))

    # ------------------------------------------------------------ 导入对话框
    def _profile_import_dialog(self) -> None:
        dialog = ProfileImportDialog(self, self.state)
        if dialog.exec_() == dialog.Accepted and dialog.result_meta:
            meta = dialog.result_meta
            self._output_auto = True
            self.refresh_all(select_profile=meta["name"])
            self._append_log("已导入 profile：%s" % meta["name"])
            for warning in meta.get("warnings") or []:
                self._append_log("警告：%s" % warning)

    def _baseline_import_dialog(self) -> None:
        dialog = BaselineImportDialog(self, self.state)
        if dialog.exec_() == dialog.Accepted and dialog.result_meta:
            meta = dialog.result_meta
            self.refresh_baselines(select=meta["name"])
            self._append_log(
                "已导入 baseline：%s（已安装 %s 个包）"
                % (meta["name"], meta.get("installed_count", 0))
            )
            for warning in meta.get("warnings") or []:
                self._append_log("警告：%s" % warning)

    def _preset_dialog(self) -> None:
        dialog = PresetDialog(self, self.state)
        if dialog.exec_() == dialog.Accepted and dialog.result_meta:
            meta = dialog.result_meta
            preset_id = dialog.selected_preset_id or ""
            self._output_auto = True
            self.refresh_all(select_profile=meta["name"])
            self._append_log(
                "已从预设 %s 创建 profile：%s（%s）"
                % (
                    preset_id,
                    meta["name"],
                    ",".join(meta.get("architectures") or []),
                )
            )
            for warning in meta.get("warnings") or []:
                self._append_log("警告：%s" % warning)
            self._set_status("已从预设创建 profile：%s" % meta["name"])

    def _profile_editor_dialog(self) -> None:
        profile_name = self._current_profile()
        if not profile_name:
            widgets_mod.show_info(self, "提示", "请先选择一个 apt 源配置")
            return
        try:
            profile_mod.load_profile(self.state, profile_name)
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "无法打开", str(exc))
            return
        dialog = ProfileEditorDialog(self, self.state, profile_name, self)
        dialog.exec_()

    def _baseline_viewer_dialog(self, name: str = "") -> None:
        target = name or self.baseline_table.selected_id() or ""
        if not target:
            widgets_mod.show_info(self, "提示", "请先选择一个 baseline")
            return
        dialog = BaselineViewerDialog(self, self.state, self, name=target)
        dialog.exec_()

    def _bundle_import_dialog(self) -> None:
        dialog = BundleImportDialog(self, self.state, self)
        if dialog.exec_() == dialog.Accepted and dialog.result:
            result = dialog.result
            self._output_auto = True
            self.refresh_all(select_profile=result["profile"])
            if result["baseline"] in self.baseline_table.rows():
                self.baseline_table.select_id(result["baseline"])
            self._append_log(
                "已导入其他主机配置（%s）：profile=%s，baseline=%s（已安装 %s 个包，%s 条源）"
                % (
                    "sosreport" if result.get("kind") == "sosreport" else "收集包",
                    result["profile"],
                    result["baseline"],
                    result.get("installed_count", 0),
                    result.get("sources", 0),
                )
            )
            for warning in result.get("warnings") or []:
                self._append_log("警告：%s" % warning)
            self._set_status("其他主机配置导入完成")

    # ------------------------------------------------------------ 快速导入
    def _quick_import_profile_system(self) -> None:
        name, ok = QInputDialog.getText(
            self, "从本机导入源配置", "给这套 apt 源配置起个名字："
        )
        if not ok or not name or not name.strip():
            return
        name = name.strip()
        try:
            default_arch = ",".join(detect_system_archs())
        except KylinPkgError:
            default_arch = ""
        arch = ask_arch(self, "目标架构", default_arch, allow_auto=False)
        if arch is None:
            return
        include_auth = widgets_mod.ask_yes_no(
            self,
            "apt 凭据",
            "是否同时导入本机 /etc/apt/auth.conf 与 auth.conf.d？\n"
            "其中可能包含私有源的明文凭据。",
        )
        try:
            meta = profile_mod.import_profile(
                self.state,
                name,
                from_system=True,
                architectures=parse_arch_list(arch) if arch.strip() else [],
                include_auth=include_auth,
            )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "导入失败", str(exc))
            return
        self._output_auto = True
        self.refresh_all(select_profile=meta["name"])
        self._append_log("已从本机导入 profile：%s" % meta["name"])
        for warning in meta.get("warnings") or []:
            self._append_log("警告：%s" % warning)

    def _quick_import_profile_rootfs(self) -> None:
        name, ok = QInputDialog.getText(
            self, "从 rootfs 导入源配置", "给这套 apt 源配置起个名字："
        )
        if not ok or not name or not name.strip():
            return
        name = name.strip()
        rootfs = widgets_mod.pick_dir(
            self, "选择 rootfs 根目录（包含 etc/apt）"
        )
        if not rootfs:
            return
        arch = ask_arch(self, "目标架构", "", allow_auto=True)
        if arch is None:
            return
        include_auth = widgets_mod.ask_yes_no(
            self,
            "apt 凭据",
            "是否同时导入 rootfs 中的 /etc/apt/auth.conf 与 auth.conf.d？\n"
            "其中可能包含私有源的明文凭据。",
        )
        try:
            meta = profile_mod.import_profile(
                self.state,
                name,
                from_rootfs=Path(rootfs),
                architectures=parse_arch_list(arch) if arch.strip() else [],
                include_auth=include_auth,
            )
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "导入失败", str(exc))
            return
        self._output_auto = True
        self.refresh_all(select_profile=meta["name"])
        self._append_log("已从 rootfs 导入 profile：%s" % meta["name"])
        for warning in meta.get("warnings") or []:
            self._append_log("警告：%s" % warning)

    def _quick_import_baseline_system(self) -> None:
        name, ok = QInputDialog.getText(
            self, "从本机导入 dpkg 状态", "给这个 baseline 起个名字："
        )
        if not ok or not name or not name.strip():
            return
        name = name.strip()
        try:
            meta = baseline_mod.import_baseline(self.state, name, from_system=True)
        except KylinPkgError as exc:
            widgets_mod.show_error(self, "导入失败", str(exc))
            return
        self.refresh_baselines(select=meta["name"])
        self._append_log(
            "已从本机导入 baseline：%s（已安装 %s 个包）"
            % (meta["name"], meta.get("installed_count", 0))
        )

    # ------------------------------------------------------------ 配色主题
    def _theme_button_text(self, mode: Optional[str] = None) -> str:
        current = theme_mod.normalize_theme(
            self._theme if mode is None else mode
        )
        if current == theme_mod.THEME_DARK:
            return "切换浅色"
        return "切换暗黑"

    def _theme_button_tip(self, mode: Optional[str] = None) -> str:
        current = theme_mod.normalize_theme(
            self._theme if mode is None else mode
        )
        if current == theme_mod.THEME_DARK:
            return "当前：暗黑模式，点击切换到浅色模式"
        return "当前：浅色模式，点击切换到暗黑模式"

    def _sync_theme_controls(self) -> None:
        action_map = getattr(self, "_theme_actions", {})
        for mode, action in action_map.items():
            action.blockSignals(True)
            try:
                action.setChecked(mode == self._theme)
            finally:
                action.blockSignals(False)
        button = getattr(self, "theme_btn", None)
        if button is not None:
            button.setText(self._theme_button_text())
            button.setToolTip(self._theme_button_tip())

    def _toggle_theme(self) -> None:
        target = (
            theme_mod.THEME_LIGHT
            if self._theme == theme_mod.THEME_DARK
            else theme_mod.THEME_DARK
        )
        self.set_theme(target)

    def set_theme(self, mode: str) -> None:
        chosen = theme_mod.normalize_theme(mode)
        app = QApplication.instance()
        if app is not None:
            theme_mod.apply_theme(app, chosen)
        self._theme = chosen
        self._sync_theme_controls()
        if self._settings_enabled:
            theme_mod.save_theme(chosen)
        if hasattr(self, "status_label"):
            self._set_status("已切换到%s" % theme_mod.theme_label(chosen))

    # ------------------------------------------------------------ 窗口设置
    def _restore_settings(self) -> None:
        if not self._settings_enabled:
            return
        try:
            settings = QSettings("kylinpkg", "gui")
            geometry = settings.value("geometry")
            if geometry is not None:
                self.restoreGeometry(geometry)
            splitter = settings.value("splitter")
            if splitter is not None and self.main_splitter.restoreState(splitter):
                top = self.main_splitter.widget(0)
                log = self.main_splitter.widget(1)
                sizes = self.main_splitter.sizes()
                min_top = top.minimumSizeHint().height()
                min_log = log.minimumSizeHint().height()
                self.main_splitter.setSizes(
                    [max(min_top, sizes[0]), max(min_log, sizes[1])]
                )
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        if self._settings_enabled:
            try:
                settings = QSettings("kylinpkg", "gui")
                settings.setValue("geometry", self.saveGeometry())
                settings.setValue("splitter", self.main_splitter.saveState())
                settings.sync()
            except Exception:
                pass
        event.accept()


# 兼容旧名字：tkinter 版类名为 App
App = MainWindow
