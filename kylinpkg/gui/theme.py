# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""PyQt5 界面主题：Fusion 风格 + 浅色卡片 QSS + 中文字体回退。"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from PyQt5.QtWidgets import QApplication

from .logic import MONO_FONT_CANDIDATES, UI_FONT_CANDIDATES

_STYLE_PATH = Path(__file__).resolve().parents[1] / "resources" / "styles" / "app.qss"
_ICON_DIR = Path(__file__).resolve().parents[1] / "resources" / "icons"
_ICON_SIZES = (16, 32, 48, 64, 128, 256)

_ui_family: Optional[str] = None
_mono_family: Optional[str] = None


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


def load_stylesheet() -> str:
    try:
        return _STYLE_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""


def apply_theme(app: QApplication) -> None:
    global _ui_family, _mono_family
    app.setStyle("Fusion")
    app.setApplicationName("Kylinpkg")
    app.setApplicationDisplayName("kylinpkg")
    app.setOrganizationName("kylinpkg")
    try:
        app.setDesktopFileName("kylinpkg")
    except Exception:
        pass

    palette = app.palette()
    palette.setColor(QPalette.Window, QColor("#f3f5f9"))
    palette.setColor(QPalette.WindowText, QColor("#1f2937"))
    palette.setColor(QPalette.Base, QColor("#ffffff"))
    palette.setColor(QPalette.AlternateBase, QColor("#f8fafc"))
    palette.setColor(QPalette.Text, QColor("#1f2937"))
    palette.setColor(QPalette.Button, QColor("#ffffff"))
    palette.setColor(QPalette.ButtonText, QColor("#1f2937"))
    palette.setColor(QPalette.Highlight, QColor("#2563eb"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipBase, QColor("#111827"))
    palette.setColor(QPalette.ToolTipText, QColor("#f9fafb"))
    palette.setColor(QPalette.PlaceholderText, QColor("#9ca3af"))
    app.setPalette(palette)

    _ui_family = _pick_family(UI_FONT_CANDIDATES)
    _mono_family = _pick_family(MONO_FONT_CANDIDATES)
    if _ui_family:
        font = QFont(_ui_family)
        font.setPointSize(10)
        app.setFont(font)
    app.setStyleSheet(load_stylesheet())
    icon = build_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)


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
