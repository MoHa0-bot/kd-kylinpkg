# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""kylinpkg 图形界面的纯逻辑层（不依赖 Qt / Tk，便于单元测试）。"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .. import profile as profile_mod
from ..arch import arch_key, parse_arch_list
from ..config import State, default_output_dir
from ..util import KylinPkgError

FULL_LABEL = "（全量闭包 / 不使用基线）"
NO_BIND_LABEL = "（不绑定）"
AUTO_ARCH_LABEL = "自动检测（按源/目标机）"

# 已确认的架构选项。GUI 直接显示 dpkg 架构名，内部仍使用 dpkg 架构名；
# 常见别名（x86_64/aarch64/mips64 等）在 arch.normalize_arch 中统一归一化。
# 已存在的 profile 若带其他架构（例如 sw64），会在选中时动态加入下拉框，
# 但不作为默认选项展示。
ARCH_OPTIONS = (
    ("amd64", "amd64"),
    ("arm64", "arm64"),
    ("mips64el", "mips64el"),
    ("loongarch64", "loongarch64"),
    ("i386", "i386（32 位 x86）"),
    ("amd64,i386", "amd64,i386（x86 + 32 位库）"),
)

_UI_FONTS = (
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "WenQuanYi Micro Hei",
    "文泉驿微米黑",
    "微软雅黑",
    "Microsoft YaHei",
    "SimHei",
    "DejaVu Sans",
)
_MONO_FONTS = (
    "Noto Sans Mono CJK SC",
    "WenQuanYi Zen Hei Mono",
    "DejaVu Sans Mono",
    "Liberation Mono",
)

UI_FONT_CANDIDATES = _UI_FONTS
MONO_FONT_CANDIDATES = _MONO_FONTS


def arch_label(value: str) -> str:
    value = (value or "").strip()
    for arch, label in ARCH_OPTIONS:
        if arch == value:
            return label
    return value


def arch_value(label: str) -> str:
    label = (label or "").strip()
    if label == AUTO_ARCH_LABEL:
        return ""
    for arch, text in ARCH_OPTIONS:
        if text == label:
            return arch
    return label


def arch_labels(include_auto: bool = False, extra: Sequence[str] = ()) -> List[str]:
    labels = [label for _arch, label in ARCH_OPTIONS]
    known = {arch for arch, _label in ARCH_OPTIONS}
    for value in extra:
        value = (value or "").strip()
        if value and value not in known:
            if value not in labels:
                labels.append(value)
    if include_auto:
        labels.insert(0, AUTO_ARCH_LABEL)
    return labels


def match_search(filter_text: str, *fields: object) -> bool:
    """搜索过滤：空关键字匹配全部，否则对给定字段做不区分大小写的子串匹配。"""
    if not filter_text:
        return True
    haystack = " ".join(str(field) for field in fields).lower()
    return filter_text.lower() in haystack


def split_packages(text: str) -> List[str]:
    return [item for item in re.split(r"[\s,，]+", (text or "").strip()) if item]


def slug_packages(packages: Sequence[str]) -> str:
    """把软件包名列表压缩为目录名片段：去版本号/架构后缀、去非法字符、下划线连接。"""
    parts: List[str] = []
    for spec in packages:
        name = str(spec).strip()
        if not name:
            continue
        # 去掉 :arch 后缀与 =version 后缀
        name = re.split(r"[:=]", name)[0]
        slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
        if not slug:
            continue
        if slug not in parts:
            parts.append(slug)
    joined = "_".join(parts)
    # 目录名过长时截断，避免超出文件系统限制。
    if len(joined) > 40:
        joined = joined[:37].rstrip("._-") + "…"
    return joined


def auto_output_name(base: str, packages: Sequence[str]) -> str:
    """在 <profile>-<arch> 之间插入包名片段：<profile>-<slug>-<arch>。"""
    slug = slug_packages(packages)
    if not slug:
        return base
    path = Path(base)
    parent = path.parent
    stem = path.name
    parts = stem.rsplit("-", 1)
    if len(parts) == 2:
        new_stem = "%s-%s-%s" % (parts[0], slug, parts[1])
    else:
        new_stem = "%s-%s" % (stem, slug)
    return str(parent / new_stem)


def user_pick_dir() -> Path:
    """文件选择框的默认目录：当前用户桌面，缺失时回退用户主目录。

    麒麟（UKUI）的桌面目录是 ~/桌面，通用环境是 ~/Desktop。
    """
    home = Path.home()
    for name in ("桌面", "Desktop"):
        candidate = home / name
        if candidate.is_dir():
            return candidate
    return home


def default_output(
    state: State,
    profile: str,
    arch_text: str,
    meta: Optional[Dict[str, object]] = None,
) -> str:
    if meta is None:
        try:
            meta = profile_mod.load_profile(state, profile)
        except KylinPkgError:
            meta = {}
    try:
        archs = parse_arch_list(arch_text)
    except KylinPkgError:
        archs = []
    if not archs:
        archs = list(meta.get("architectures") or [])
    try:
        key = arch_key(archs) if archs else "arch"
    except KylinPkgError:
        key = "arch"
    return str(default_output_dir(profile, key))


def profile_info_line(state: State, profile_name: str) -> str:
    """配置信息区的只读摘要行。"""
    try:
        meta = profile_mod.load_profile(state, profile_name)
    except KylinPkgError as exc:
        return "读取配置信息失败：%s" % exc
    origin = meta.get("origin") or {}
    parts = [
        "状态目录：%s" % state.profile_dir(profile_name),
        "默认基线：%s" % (meta.get("baseline") or "全量闭包"),
        "源条数：%d" % len(meta.get("sources_summary") or []),
        "来源：%s" % (origin.get("kind") or "-"),
    ]
    if meta.get("with_auth"):
        parts.append("含 apt 凭据")
    return "    ".join(parts)
