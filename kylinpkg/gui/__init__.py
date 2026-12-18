# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""kylinpkg 图形界面入口（PyQt5 为主，tkinter 为过渡期兜底）。

设置环境变量 KYLINPKG_GUI_TOOLKIT=tk 或传入 --tk 可强制使用旧版 tkinter 界面。
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

from .. import baseline as baseline_mod
from ..config import State
from .logic import (
    ARCH_OPTIONS,
    AUTO_ARCH_LABEL,
    FULL_LABEL,
    NO_BIND_LABEL,
    arch_label,
    arch_labels,
    arch_value,
    match_search,
    slug_packages,
)

__all__ = [
    "ARCH_OPTIONS",
    "AUTO_ARCH_LABEL",
    "FULL_LABEL",
    "NO_BIND_LABEL",
    "App",
    "MainWindow",
    "main",
    "qt_available",
    "run_gui",
]


def qt_available() -> bool:
    try:
        import PyQt5.QtWidgets  # noqa: F401
    except Exception:
        return False
    return True


def _prefer_tk() -> bool:
    return os.environ.get("KYLINPKG_GUI_TOOLKIT", "").strip().lower() == "tk"


def __getattr__(name: str):
    # 延迟导入 Qt 组件：缺少 PyQt5 时仍可回退 tkinter，不影响本模块导入。
    if name in ("App", "MainWindow"):
        from .main_window import MainWindow

        return MainWindow
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def run_gui(state: State) -> None:
    """启动图形界面：PyQt5 可用时用 Qt，否则回退 tkinter。"""
    if _prefer_tk() or not qt_available():
        from .. import gui_tk

        gui_tk.run_gui(state)
        return

    from PyQt5.QtWidgets import QApplication

    from . import theme
    from .main_window import MainWindow

    theme.enable_high_dpi()
    app = QApplication.instance()
    if app is None:
        app = QApplication([sys.argv[0] if sys.argv else "kylinpkg-gui"])
    theme.apply_theme(app, theme.load_saved_theme())
    window = MainWindow(state)
    window.show()
    app.exec_()


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kylinpkg-gui", description="kylinpkg 图形界面"
    )
    parser.add_argument("--state", type=Path, help="状态目录（与命令行共用）")
    parser.add_argument(
        "--tk", action="store_true", help="使用旧版 tkinter 界面（过渡期兜底）"
    )
    args = parser.parse_args(argv)
    tk_argv = ["--state", str(args.state)] if args.state else []

    state = State(args.state).ensure()
    try:
        baseline_mod.ensure_builtin_baselines(state)  # 内置基线默认导入（幂等）
    except Exception:
        pass  # 自动导入失败不阻塞 GUI 启动

    if args.tk or _prefer_tk():
        from .. import gui_tk

        return gui_tk.main(tk_argv)

    if not qt_available():
        sys.stderr.write(
            "提示：未找到 PyQt5（python3-pyqt5），回退到 tkinter 界面。\n"
        )
        from .. import gui_tk

        return gui_tk.main(tk_argv)

    try:
        run_gui(state)
    except Exception as exc:  # 缺少显示服务等
        print("无法启动图形界面：%s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
