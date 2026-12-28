# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""PyQt5 图形界面冒烟测试（无显示环境自动使用 offscreen 平台）。"""

import os
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

os.environ.setdefault("KYLINPKG_GUI_NO_SETTINGS", "1")
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt5.QtWidgets import QAbstractButton, QApplication, QDialog, QLabel, QPushButton

    _QT_IMPORT_ERROR = None
except Exception as exc:  # noqa: BLE001 - 可选依赖
    QAbstractButton = None
    QApplication = None
    QDialog = None
    QLabel = None
    QPushButton = None
    _QT_IMPORT_ERROR = exc


def _pump(app, condition=None, timeout: float = 5.0) -> None:
    """驱动 Qt 事件循环，直到条件满足或超时。"""
    deadline = time.time() + timeout
    while True:
        app.processEvents()
        if condition is None or condition():
            return
        if time.time() > deadline:
            return
        time.sleep(0.02)


@unittest.skipUnless(QApplication is not None, "需要 PyQt5（python3-pyqt5）")
class QtGuiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        from kylinpkg.gui import theme

        theme.apply_theme(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.app.processEvents()

    # ------------------------------------------------------------ 工具
    def _walk_widgets(self, widget):
        yield widget
        for child in widget.children():
            if hasattr(child, "children"):
                yield from self._walk_widgets(child)

    def _assert_no_ellipsis(self, widget):
        for child in self._walk_widgets(widget):
            if isinstance(child, QAbstractButton):
                self.assertNotIn("…", child.text())

    def _make_env(self, root_dir: Path):
        from kylinpkg import baseline, profile
        from kylinpkg.config import State

        state = State(root_dir / "state").ensure()
        repo_dir = root_dir / "repo"
        repo_dir.mkdir()
        (repo_dir / "dummy.deb").write_bytes(b"x")
        sources = root_dir / "sources.list"
        sources.write_text(
            "deb [trusted=yes] file:%s ./\n" % repo_dir, encoding="utf-8"
        )
        profile.import_profile(
            state, "p1", sources_files=[sources], architectures=["amd64"]
        )
        status = root_dir / "status"
        status.write_text(
            "Package: libc6\n"
            "Status: install ok installed\n"
            "Architecture: amd64\n"
            "Version: 2.31-1\n"
            "Description: libc\n",
            encoding="utf-8",
        )
        baseline.import_baseline(state, "b1", status_file=status)
        return state

    # ------------------------------------------------------------ 主窗口
    def test_package_search_dialog(self):
        from kylinpkg.gui.dialogs.package_search import PackageSearchDialog

        dialog = PackageSearchDialog(None, {
            "keyword": "lib", "total": 2, "packages": ["liba", "libb"],
        })
        try:
            self.assertEqual(dialog.packages, ["liba", "libb"])
            self.assertEqual(dialog.selected_packages(), [])
        finally:
            dialog.close()

    def test_layout_minimum_size_fits_without_overlap(self):
        """窗口缩到最小时，卡片内控件不能重叠、也不应出现横向滚动条。"""
        from kylinpkg.gui.main_window import MainWindow

        with tempfile.TemporaryDirectory(prefix="kylinpkg-gui-test-") as tmp:
            state = self._make_env(Path(tmp))
            app = self.app
            window = MainWindow(state)
            try:
                window.show()
                window.resize(window.minimumSize())
                _pump(app)
                top = window.main_splitter.widget(0)
                log_card = window.main_splitter.widget(1)
                self.assertEqual(window.size(), window.minimumSize())
                # 顶部面板（两张卡片 + 参数卡片）高度不小于布局最小高度
                self.assertGreaterEqual(top.height(), top.minimumSizeHint().height())
                # 源卡片高度不小于其布局最小高度，表格与按钮行不重叠
                for card, table in (
                    (window.profile_card, window.profile_table),
                    (window.baseline_card, window.baseline_table),
                ):
                    self.assertGreaterEqual(
                        card.height(), card.minimumSizeHint().height()
                    )
                    self.assertLessEqual(table.geometry().bottom(), card.height())
                    self.assertFalse(table.horizontalScrollBar().isVisible())
                # 参数卡片完整落在顶部面板内
                self.assertLessEqual(
                    window.params_card.geometry().bottom(), top.height()
                )
                # 日志区同样不能低于自己的最小高度
                self.assertGreaterEqual(
                    log_card.height(), log_card.minimumSizeHint().height()
                )
                # 窗口最小高度必须覆盖布局真实需要的高度，否则会被压扁
                self.assertGreaterEqual(
                    window.minimumHeight(), window.minimumSizeHint().height()
                )
            finally:
                window.close()

    def test_main_window_and_dialogs(self):
        from kylinpkg.gui import FULL_LABEL
        from kylinpkg.gui import widgets as widgets_mod
        from kylinpkg.gui.dialogs.baseline_import import BaselineImportDialog
        from kylinpkg.gui.dialogs.baseline_viewer import BaselineViewerDialog
        from kylinpkg.gui.dialogs.bundle_import import BundleImportDialog
        from kylinpkg.gui.dialogs.history import HistoryDialog
        from kylinpkg.gui.dialogs.preset import PresetDialog
        from kylinpkg.gui.dialogs.profile_import import ProfileImportDialog
        from kylinpkg.gui.dialogs.version_picker import VersionPickerDialog
        from kylinpkg.gui.main_window import MainWindow
        from kylinpkg.util import CancelToken, run

        with tempfile.TemporaryDirectory(prefix="kylinpkg-gui-test-") as tmp:
            root_dir = Path(tmp)
            state = self._make_env(root_dir)
            app = self.app
            window = MainWindow(state)
            try:
                _pump(app)
                self.assertEqual(window.profile_table.rows(), ["p1"])
                self.assertEqual(window.baseline_table.rows(), ["b1"])
                baseline_values = [
                    window.baseline_combo.itemText(i)
                    for i in range(window.baseline_combo.count())
                ]
                self.assertIn(FULL_LABEL, baseline_values)
                self.assertIn("b1", baseline_values)

                # baseline 面板不显示"已安装包"列
                model = window.baseline_table.model()
                headings = [
                    model.headerData(col, 1)
                    for col in range(window.baseline_table.columnCount())
                ]
                self.assertNotIn("已安装包", headings)

                # 搜索栏过滤列表显示，下拉框仍保留全部可选值
                window.baseline_search.setText("b1")
                _pump(app)
                self.assertEqual(window.baseline_table.rows(), ["b1"])
                window.baseline_search.setText("无匹配关键字")
                _pump(app)
                self.assertEqual(window.baseline_table.rows(), [])
                values = [
                    window.baseline_combo.itemText(i)
                    for i in range(window.baseline_combo.count())
                ]
                self.assertIn("b1", values)
                window.baseline_search.setText("")
                _pump(app)
                self.assertEqual(window.baseline_table.rows(), ["b1"])
                window.profile_search.setText("p1")
                _pump(app)
                self.assertEqual(window.profile_table.rows(), ["p1"])
                window.profile_search.setText("无匹配关键字")
                _pump(app)
                self.assertEqual(window.profile_table.rows(), [])
                p_values = [
                    window.profile_combo.itemText(i)
                    for i in range(window.profile_combo.count())
                ]
                self.assertIn("p1", p_values)
                window.profile_search.setText("")
                _pump(app)
                self.assertEqual(window.profile_table.rows(), ["p1"])
                window.profile_table.select_id("p1")
                _pump(app)
                self.assertEqual(window._current_arch_value(), "amd64")
                window.packages_edit.setText("bash")
                self.assertTrue(window.deps_check.isChecked())
                self.assertTrue(window._collect_params()["with_dependencies"])
                window.deps_check.setChecked(False)
                self.assertFalse(window._collect_params()["with_dependencies"])
                window.deps_check.setChecked(True)
                self._assert_no_ellipsis(window)

                # profile 按钮行：更多菜单收纳导入入口
                button_texts = [
                    child.text()
                    for child in window.profile_card.findChildren(QPushButton)
                ]
                for text in ("从预设创建", "从本机导入", "编辑源配置", "更多", "删除"):
                    self.assertIn(text, button_texts)
                self.assertNotIn("导入源配置", button_texts)
                self.assertNotIn("从 rootfs 导入", button_texts)
                more_actions = [action.text() for action in window.more_btn.menu().actions()]
                self.assertEqual(more_actions, ["导入源配置", "从 rootfs 导入"])

                # 「追加到现有目录」随「生成离线 apt 源」联动
                window.repo_check.setChecked(False)
                self.assertFalse(window.merge_check.isEnabled())
                window.repo_check.setChecked(True)
                self.assertTrue(window.merge_check.isEnabled())

                # 中断按钮：用 sleep 模拟长时间任务，验证中断链路
                token = CancelToken()

                def slow_work():
                    run(["sleep", "10"], timeout=20, cancel=token)
                    return "未中断"

                with unittest.mock.patch.object(
                    widgets_mod, "show_error", lambda *a, **k: None
                ):
                    window._start_task(slow_work, "测试", token=token)
                    _pump(app)
                    self.assertTrue(window.busy)
                    window._cancel_task()
                    _pump(app, condition=lambda: not window.busy)
                self.assertFalse(window.busy)
                self.assertEqual(window.status_text, "已中断")
                self._assert_no_ellipsis(window)

                # 回调型后台任务
                seen = {}
                window._start_task(
                    lambda: {"ok": True},
                    "查询",
                    token=CancelToken(),
                    on_success=lambda data: seen.update(data),
                )
                _pump(app, condition=lambda: not window.busy)
                self.assertFalse(window.busy)
                self.assertTrue(seen.get("ok"))

                # 清理缓存
                cache_file = state.roots_dir / "p1" / "amd64" / "cache.bin"
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_bytes(b"x" * 100)
                with unittest.mock.patch.object(
                    widgets_mod, "ask_yes_no", lambda *a, **k: True
                ):
                    window._clear_cache()
                self.assertEqual(state.cache_size(), 0)
                self.assertIn("缓存已清理", window.status_text)

                # 各对话框可正常构建且按钮无省略号
                for dialog in (
                    ProfileImportDialog(window, state),
                    BaselineImportDialog(window, state),
                    PresetDialog(window, state),
                    BundleImportDialog(window, state, window),
                    HistoryDialog(window, window, state),
                ):
                    _pump(app)
                    self._assert_no_ellipsis(dialog)
                    dialog.close()

                # 预设对话框预览与列表
                preset_dialog = PresetDialog(window, state)
                _pump(app)
                self.assertEqual(preset_dialog.table.row_count(), 49)
                self.assertIn("ID：", preset_dialog.preview.toPlainText())
                self.assertEqual(
                    preset_dialog.name_edit.text(), preset_dialog.table.selected_id()
                )
                preset_dialog.close()

                # 「选择文件」与「选择目录」都默认打开当前用户桌面
                bundle_dialog = BundleImportDialog(window, state, window)
                captured = {}

                def fake_pick_file(parent, title, filter_str="", initialdir=None):
                    captured["file"] = initialdir
                    return ""

                def fake_pick_dir(parent, title, initialdir=None):
                    captured["dir"] = initialdir
                    return ""

                with unittest.mock.patch.object(
                    widgets_mod, "pick_file", fake_pick_file
                ), unittest.mock.patch.object(widgets_mod, "pick_dir", fake_pick_dir):
                    bundle_dialog._choose_file()
                    bundle_dialog._choose_dir()
                expected_dir = str(widgets_mod.user_pick_dir())
                self.assertEqual(str(captured["file"]), expected_dir)
                self.assertEqual(str(captured["dir"]), expected_dir)
                bundle_dialog.close()

                # baseline 查看器：列出包记录、搜索实时过滤
                viewer = BaselineViewerDialog(window, state, window, name="b1")
                _pump(app)
                self._assert_no_ellipsis(viewer)
                self.assertEqual(viewer.table.rows(), ["0"])
                self.assertEqual(viewer.table.cell_text(0, 0), "libc6")
                self.assertIn("libc6", viewer.detail.toPlainText())
                viewer.search_edit.setText("无匹配关键字")
                _pump(app)
                self.assertEqual(viewer.table.rows(), [])
                viewer.close()

                # 版本选择对话框：多选并加入软件包列表
                version_data = {
                    "package": "p1",
                    "installed": None,
                    "candidate": "2.0",
                    "versions": [
                        {
                            "version": "2.0",
                            "priority": 500,
                            "sources": ["http://example.invalid stable/main"],
                            "architectures": ["amd64"],
                            "downloadable": True,
                            "installed": False,
                            "candidate": True,
                        },
                        {
                            "version": "1.0",
                            "priority": 500,
                            "sources": ["http://example.invalid stable/main"],
                            "architectures": ["amd64"],
                            "downloadable": True,
                            "installed": False,
                            "candidate": False,
                        },
                    ],
                }
                version_dialog = VersionPickerDialog(
                    window, "p1", version_data, on_add=window._on_versions_added
                )
                self._assert_no_ellipsis(version_dialog)
                version_dialog.table.select_id("0")
                version_dialog.table.select_id("1", additive=True)
                _pump(app)
                version_dialog.add_selected()
                _pump(app)
                self.assertEqual(window.packages_edit.text(), "bash p1=2.0 p1=1.0")
                self.assertIn("已加入版本", window.log_view.toPlainText())
            finally:
                window.close()
                _pump(app)

    # ------------------------------------------------------------ 源配置编辑器
    def test_profile_editor_copy_and_info(self):
        from kylinpkg import profile
        from kylinpkg.gui import widgets as widgets_mod
        from kylinpkg.gui.dialogs.profile_editor import ProfileEditorDialog
        from kylinpkg.gui.main_window import MainWindow

        with tempfile.TemporaryDirectory(prefix="kylinpkg-gui-test-") as tmp:
            root_dir = Path(tmp)
            state = self._make_env(root_dir)
            keyring = state.profile_dir("p1") / "keyrings" / "trusted.gpg.d" / "fake.gpg"
            keyring.parent.mkdir(parents=True, exist_ok=True)
            keyring.write_bytes(b"\x99\x01binary")
            app = self.app
            window = MainWindow(state)
            dialog = None
            try:
                window.profile_table.select_id("p1")
                _pump(app)
                dialog = ProfileEditorDialog(window, state, "p1", window)
                _pump(app)
                self._assert_no_ellipsis(dialog)
                editor = dialog.editor
                self.assertIn("deb [trusted=yes]", editor.toPlainText())

                # 可编辑文件内容可全选复制到剪贴板
                editor.selectAll()
                editor.copy()
                _pump(app)
                self.assertIn("file:", widgets_mod.clipboard_text())

                # 复制全部按钮
                widgets_mod.copy_text("abc")
                self.assertEqual(widgets_mod.clipboard_text(), "abc")
                dialog.do_copy_all()
                self.assertIn("deb [trusted=yes]", widgets_mod.clipboard_text())

                # 只读 keyring 文件仍可选中复制，但不可编辑/保存/粘贴
                dialog.table.select_id("keyrings/trusted.gpg.d/fake.gpg")
                _pump(app)
                self.assertEqual(dialog.current_rel, "keyrings/trusted.gpg.d/fake.gpg")
                self.assertIn("keyring", editor.toPlainText())
                self.assertTrue(editor.isReadOnly())
                self.assertFalse(dialog.save_btn.isEnabled())
                self.assertFalse(dialog.paste_btn.isEnabled())

                # 顶部配置信息区：名称/架构输入框 + 应用按钮存在
                label_texts = [label.text() for label in dialog.findChildren(QLabel)]
                label_texts += [
                    button.text() for button in dialog.findChildren(QAbstractButton)
                ]
                for label in ("配置名称：", "目标架构：", "应用"):
                    self.assertIn(label, label_texts)

                # 重命名：同步迁移并刷新主窗口
                dialog.name_edit.setText("p2")
                with unittest.mock.patch.object(
                    widgets_mod, "ask_yes_no", lambda *a, **k: True
                ):
                    dialog.do_apply_info()
                _pump(app)
                self.assertEqual(window.profile_table.rows(), ["p2"])
                self.assertEqual(dialog.windowTitle(), "查看/编辑 apt 源配置 - p2")
                self.assertIn("已重命名", dialog.status_label.text())

                # 改架构
                dialog.arch_edit.setText("amd64,arm64")
                with unittest.mock.patch.object(
                    widgets_mod, "ask_yes_no", lambda *a, **k: True
                ):
                    dialog.do_apply_info()
                _pump(app)
                meta = profile.load_profile(state, "p2")
                self.assertEqual(meta.get("architectures"), ["amd64", "arm64"])
                self.assertIn("目标架构已更新为 amd64,arm64", dialog.status_label.text())
            finally:
                if dialog is not None:
                    dialog.editor.document().setModified(False)
                    dialog.dirty = False
                    dialog.close()
                window.close()
                _pump(app)

    # ------------------------------------------------------------ 日志复制
    def test_log_view_copyable(self):
        from kylinpkg.gui import widgets as widgets_mod
        from kylinpkg.gui.main_window import MainWindow

        with tempfile.TemporaryDirectory(prefix="kylinpkg-gui-test-") as tmp:
            state = self._make_env(Path(tmp))
            app = self.app
            window = MainWindow(state)
            try:
                log_view = window.log_view
                self.assertTrue(log_view.isReadOnly())
                window._append_log("第一行日志内容")
                window._append_log("第二行日志内容")
                _pump(app)
                self.assertTrue(log_view.isReadOnly())
                text = log_view.toPlainText()
                self.assertIn("第一行日志内容", text)
                self.assertIn("第二行日志内容", text)

                # 全选复制（只读状态仍可选中/复制）
                log_view.selectAll()
                log_view.copy()
                _pump(app)
                clip = widgets_mod.clipboard_text()
                self.assertIn("第一行日志内容", clip)
                self.assertIn("第二行日志内容", clip)

                # 清空
                window._clear_log()
                self.assertEqual(log_view.toPlainText(), "")
            finally:
                window.close()
                _pump(app)


    # ------------------------------------------------------------ 配色主题
    def test_theme_switching_default_dark(self):
        from PyQt5.QtGui import QPalette

        from kylinpkg.gui import theme
        from kylinpkg.gui.main_window import MainWindow

        app = self.app
        # 默认暗黑；显式不传参数时也使用当前（初始默认）主题
        self.assertEqual(theme.DEFAULT_THEME, "dark")
        self.assertEqual(theme.current_theme(), "dark")
        theme.apply_theme(app)
        self.assertEqual(theme.current_theme(), "dark")

        dark_qss = theme.load_stylesheet("dark")
        light_qss = theme.load_stylesheet("light")
        self.assertIn("#11151b", dark_qss)
        self.assertIn("#f3f5f9", light_qss)
        self.assertNotEqual(dark_qss, light_qss)
        # QSS 占位符替换为真实图标目录，复选框/单选框标记图存在
        for qss in (dark_qss, light_qss):
            self.assertNotIn("@ICON_DIR@", qss)
            self.assertIn("checkbox-check.png", qss)
            self.assertIn("radio-dot.png", qss)
        self.assertTrue((theme._ICON_DIR / "checkbox-check.png").is_file())
        self.assertTrue((theme._ICON_DIR / "radio-dot.png").is_file())
        self.assertEqual(theme.normalize_theme("dark"), "dark")
        self.assertEqual(theme.normalize_theme("light"), "light")
        self.assertEqual(theme.normalize_theme("浅色模式"), "light")
        self.assertEqual(theme.normalize_theme("未知主题"), "dark")
        self.assertEqual(theme.normalize_theme(None), "dark")
        self.assertEqual(theme.theme_label("dark"), "暗黑模式")
        self.assertEqual(theme.theme_label("light"), "浅色模式")
        self.assertEqual(
            theme.build_palette("dark").color(QPalette.Window).name(), "#11151b"
        )
        self.assertEqual(
            theme.build_palette("light").color(QPalette.Window).name(), "#f3f5f9"
        )

        with tempfile.TemporaryDirectory(prefix="kylinpkg-gui-test-") as tmp:
            state = self._make_env(Path(tmp))
            window = MainWindow(state)
            try:
                self.assertEqual(window._theme, "dark")
                self.assertEqual(window.theme_btn.text(), "切换浅色")
                menu_titles = [action.text() for action in window.menuBar().actions()]
                self.assertIn("外观", menu_titles)
                self.assertTrue(window._theme_actions["dark"].isChecked())
                self.assertFalse(window._theme_actions["light"].isChecked())
                self.assertEqual(
                    app.palette().color(QPalette.Window).name(), "#11151b"
                )
                self.assertIn("#11151b", app.styleSheet())

                # 顶部按钮切换：暗黑 → 浅色
                window.theme_btn.click()
                _pump(app)
                self.assertEqual(window._theme, "light")
                self.assertEqual(theme.current_theme(), "light")
                self.assertEqual(window.theme_btn.text(), "切换暗黑")
                self.assertTrue(window._theme_actions["light"].isChecked())
                self.assertFalse(window._theme_actions["dark"].isChecked())
                self.assertEqual(
                    app.palette().color(QPalette.Window).name(), "#f3f5f9"
                )
                self.assertIn("#f3f5f9", app.styleSheet())
                self.assertIn("已切换到浅色模式", window.status_text)
                self._assert_no_ellipsis(window)

                # 「外观」菜单动作切回暗黑
                window._theme_actions["dark"].trigger()
                _pump(app)
                self.assertEqual(window._theme, "dark")
                self.assertEqual(window.theme_btn.text(), "切换浅色")
                self.assertTrue(window._theme_actions["dark"].isChecked())
                self.assertEqual(
                    app.palette().color(QPalette.Window).name(), "#11151b"
                )
                self.assertIn("已切换到暗黑模式", window.status_text)

                # 未知主题名回退暗黑
                window.set_theme("no-such-theme")
                self.assertEqual(window._theme, "dark")
                self.assertTrue(window._theme_actions["dark"].isChecked())
            finally:
                theme.apply_theme(app, "dark")
                window.close()
                _pump(app)

    def test_theme_settings_persistence(self):
        from kylinpkg.gui import theme

        class FakeSettings:
            store = {}

            def __init__(self, *_args, **_kwargs):
                pass

            def value(self, key, default=None):
                return self.store.get(key, default)

            def setValue(self, key, value):
                self.store[key] = value

            def sync(self):
                pass

        FakeSettings.store = {}
        with unittest.mock.patch.object(theme, "QSettings", FakeSettings), \
                unittest.mock.patch.dict(
                    os.environ,
                    {"KYLINPKG_GUI_NO_SETTINGS": "", "QT_QPA_PLATFORM": "xcb"},
                ):
            # 无保存记录时默认暗黑
            self.assertEqual(theme.load_saved_theme(), "dark")
            # 保存后可读回
            self.assertEqual(theme.save_theme("light"), "light")
            self.assertEqual(FakeSettings.store.get("theme"), "light")
            self.assertEqual(theme.load_saved_theme(), "light")
            # 非法值回退默认暗黑
            FakeSettings.store["theme"] = "bogus"
            self.assertEqual(theme.load_saved_theme(), "dark")
        # 测试环境关闭设置持久化时不写入
        with unittest.mock.patch.object(theme, "QSettings", FakeSettings), \
                unittest.mock.patch.dict(
                    os.environ, {"KYLINPKG_GUI_NO_SETTINGS": "1"}
                ):
            FakeSettings.store = {}
            theme.save_theme("light")
            self.assertEqual(FakeSettings.store, {})
            self.assertEqual(theme.load_saved_theme(), "dark")


if __name__ == "__main__":
    unittest.main()
