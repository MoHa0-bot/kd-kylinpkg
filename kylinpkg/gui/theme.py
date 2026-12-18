# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""PyQt5 界面主题：Fusion 风格 + 暗黑/浅色双配色 QSS + 中文字体回退。

默认使用暗黑模式；用户可在界面顶部按钮或「外观」菜单切换，选择保存在
QSettings("kylinpkg", "gui") 的 theme 键中。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Optional, Sequence

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from PyQt5.QtWidgets import QApplication

from .logic import MONO_FONT_CANDIDATES, UI_FONT_CANDIDATES

_STYLE_DIR = Path(__file__).resolve().parents[1] / "resources" / "styles"
_ICON_DIR = Path(__file__).resolve().parents[1] / "resources" / "icons"
_ICON_SIZES = (16, 32, 48, 64, 128, 256)

THEME_DARK = "dark"
THEME_LIGHT = "light"
DEFAULT_THEME = THEME_DARK
THEMES = (THEME_DARK, THEME_LIGHT)
THEME_LABELS: Dict[str, str] = {
    THEME_DARK: "暗黑模式",
    THEME_LIGHT: "浅色模式",
}
_STYLE_FILES: Dict[str, str] = {
    THEME_DARK: "app-dark.qss",
    THEME_LIGHT: "app-light.qss",
}
_THEME_ALIASES: Dict[str, str] = {
    "dark": THEME_DARK,
    "暗黑": THEME_DARK,
    "暗黑模式": THEME_DARK,
    "深色": THEME_DARK,
    "深色模式": THEME_DARK,
    "light": THEME_LIGHT,
    "浅色": THEME_LIGHT,
    "浅色模式": THEME_LIGHT,
    "亮色": THEME_LIGHT,
    "亮色模式": THEME_LIGHT,
}
_SETTINGS_ORG = "kylinpkg"
_SETTINGS_APP = "gui"
_SETTINGS_KEY = "theme"

# 两套配色的调色板：QSS 负责控件外观，QPalette 负责 Fusion 自绘部分
# （复选框/单选框指示器、下拉箭头、消息框、文件对话框等原生控件）。
_PALETTES: Dict[str, Dict[str, str]] = {
    THEME_DARK: {
        "window": "#11151b",
        "window_text": "#dbe3ee",
        "base": "#12161c",
        "alternate_base": "#181e26",
        "text": "#e5ecf5",
        "button": "#1c222b",
        "button_text": "#e2e9f2",
        "bright_text": "#ffffff",
        "highlight": "#2563eb",
        "highlighted_text": "#ffffff",
        "tooltip_base": "#0a0d11",
        "tooltip_text": "#f1f5f9",
        "placeholder_text": "#6f7c8d",
        "link": "#60a5fa",
        "disabled_text": "#5d6877",
        "disabled_base": "#171c23",
        "disabled_button": "#171c23",
    },
    THEME_LIGHT: {
        "window": "#f3f5f9",
        "window_text": "#1f2937",
        "base": "#ffffff",
        "alternate_base": "#f8fafc",
        "text": "#1f2937",
        "button": "#ffffff",
        "button_text": "#1f2937",
        "bright_text": "#ffffff",
        "highlight": "#2563eb",
        "highlighted_text": "#ffffff",
        "tooltip_base": "#111827",
        "tooltip_text": "#f9fafb",
        "placeholder_text": "#9ca3af",
        "link": "#1d4ed8",
        "disabled_text": "#9ca3af",
        "disabled_base": "#f1f5f9",
        "disabled_button": "#f1f5f9",
    },
}

_ui_family: Optional[str] = None
_mono_family: Optional[str] = None
_current_theme: str = DEFAULT_THEME


def enable_high_dpi() -> None:
    """高 DPI 支持，必须在创建 QApplication 之前调用。"""
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)


def _pick_family(candidates: Sequence[str]) -> Optional[str]:
    try:
        families = set(QFontDatabase().families())
    except Exception:
        return None
    for name in candidates:
        if name in families:
            return name
    return None


def build_icon() -> QIcon:
    """加载随包分发的多尺寸 PNG 图标（无 QtSvg 依赖）。"""
    icon = QIcon()
    for size in _ICON_SIZES:
        path = _ICON_DIR / ("kylinpkg-%d.png" % size)
        if path.is_file():
            icon.addFile(str(path))
    return icon


def normalize_theme(mode: Optional[str]) -> str:
    """把外部传入的主题名归一化为 dark/light，未知值回退默认暗黑。"""
    if mode is None:
        return DEFAULT_THEME
    text = str(mode).strip().lower()
    return _THEME_ALIASES.get(text, DEFAULT_THEME)


def theme_label(mode: Optional[str] = None) -> str:
    """返回主题的中文显示名。"""
    return THEME_LABELS[normalize_theme(mode if mode is not None else _current_theme)]


def current_theme() -> str:
    """当前生效的主题（dark / light）。"""
    return _current_theme


def load_stylesheet(mode: Optional[str] = None) -> str:
    """读取指定主题的 QSS；省略时读取当前主题。

    QSS 中的 @ICON_DIR@ 占位符会替换为图标目录绝对路径，供复选框/单选框
    的选中标记图片使用（QSS 的相对路径基于进程工作目录，不可靠）。
    """
    key = normalize_theme(mode if mode is not None else _current_theme)
    path = _STYLE_DIR / _STYLE_FILES[key]
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    icon_dir = str(_ICON_DIR).replace("\\", "/")
    return text.replace("@ICON_DIR@", icon_dir)


def build_palette(mode: Optional[str] = None) -> QPalette:
    """构造指定主题的 QPalette（不修改应用）。"""
    colors = _PALETTES[normalize_theme(mode)]
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(colors["window"]))
    palette.setColor(QPalette.WindowText, QColor(colors["window_text"]))
    palette.setColor(QPalette.Base, QColor(colors["base"]))
    palette.setColor(QPalette.AlternateBase, QColor(colors["alternate_base"]))
    palette.setColor(QPalette.Text, QColor(colors["text"]))
    palette.setColor(QPalette.Button, QColor(colors["button"]))
    palette.setColor(QPalette.ButtonText, QColor(colors["button_text"]))
    palette.setColor(QPalette.BrightText, QColor(colors["bright_text"]))
    palette.setColor(QPalette.Highlight, QColor(colors["highlight"]))
    palette.setColor(QPalette.HighlightedText, QColor(colors["highlighted_text"]))
    palette.setColor(QPalette.ToolTipBase, QColor(colors["tooltip_base"]))
    palette.setColor(QPalette.ToolTipText, QColor(colors["tooltip_text"]))
    palette.setColor(QPalette.PlaceholderText, QColor(colors["placeholder_text"]))
    palette.setColor(QPalette.Link, QColor(colors["link"]))
    for group in (QPalette.Disabled,):
        palette.setColor(group, QPalette.WindowText, QColor(colors["disabled_text"]))
        palette.setColor(group, QPalette.Text, QColor(colors["disabled_text"]))
        palette.setColor(group, QPalette.ButtonText, QColor(colors["disabled_text"]))
        palette.setColor(group, QPalette.Base, QColor(colors["disabled_base"]))
        palette.setColor(group, QPalette.Button, QColor(colors["disabled_button"]))
    return palette


def apply_theme(app: QApplication, mode: Optional[str] = None) -> str:
    """应用主题到整个应用；mode 省略时沿用当前主题（初始默认暗黑）。"""
    global _ui_family, _mono_family, _current_theme
    chosen = normalize_theme(mode if mode is not None else _current_theme)
    app.setStyle("Fusion")
    app.setApplicationName("Kylinpkg")
    app.setApplicationDisplayName("kylinpkg")
    app.setOrganizationName("kylinpkg")
    try:
        app.setDesktopFileName("kylinpkg")
    except Exception:
        pass

    app.setPalette(build_palette(chosen))

    _ui_family = _pick_family(UI_FONT_CANDIDATES)
    _mono_family = _pick_family(MONO_FONT_CANDIDATES)
    if _ui_family:
        font = QFont(_ui_family)
        font.setPointSize(10)
        app.setFont(font)
    app.setStyleSheet(load_stylesheet(chosen))
    _current_theme = chosen
    icon = build_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    return chosen


def _settings_persistable() -> bool:
    if os.environ.get("KYLINPKG_GUI_NO_SETTINGS"):
        return False
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    return True


def load_saved_theme() -> str:
    """读取上次保存的主题；未保存或读取失败时返回默认暗黑。"""
    if not _settings_persistable():
        return DEFAULT_THEME
    try:
        settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
        value = settings.value(_SETTINGS_KEY)
        if value is None:
            return DEFAULT_THEME
        return normalize_theme(str(value))
    except Exception:
        return DEFAULT_THEME


def save_theme(mode: Optional[str] = None) -> str:
    """把主题选择写入 QSettings；返回实际保存的归一化主题名。"""
    chosen = normalize_theme(mode if mode is not None else _current_theme)
    if not _settings_persistable():
        return chosen
    try:
        settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
        settings.setValue(_SETTINGS_KEY, chosen)
        settings.sync()
    except Exception:
        pass
    return chosen


def ui_font(point_size: Optional[int] = None, bold: bool = False) -> QFont:
    font = QFont(_ui_family) if _ui_family else QFont()
    font.setPointSize(point_size if point_size is not None else 10)
    font.setBold(bold)
    return font


def mono_font(point_size: Optional[int] = None) -> QFont:
    if _mono_family:
        font = QFont(_mono_family)
    else:
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    font.setPointSize(point_size if point_size is not None else 10)
    font.setStyleHint(QFont.Monospace)
    return font
