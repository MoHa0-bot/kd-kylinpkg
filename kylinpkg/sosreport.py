# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""sosreport 解包目录：识别、摘要与 dpkg -l → dpkg status 重建。

sosreport 不采集 /var/lib/dpkg/status（var/lib/dpkg 是空目录），但
sos_commands/dpkg/dpkg_-l 保存了完整的 dpkg -l 输出。本模块把其中的
ii（已安装）记录重建为简化 status 文本（Package/Status/Version/
Architecture/Description），供 baseline 导入使用。

已知限制（会作为警告透出）：
- 重建的 status 没有 Depends/Pre-Depends 等依赖字段，增量补包按
  「包名 + 版本」判断已安装状态；
- rc（残留配置）、iH（半安装）等非 ii 状态的包不纳入基线；
- dpkg -l 的描述列只有单行。
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .util import KylinPkgError

DPKG_L_REL = "sos_commands/dpkg/dpkg_-l"


def is_sosreport_dir(path: Path) -> bool:
    """判断目录是否是 sosreport 解包目录。

    要求同时具备 etc/apt 与 sos_commands（或内容为 sosreport 的 version.txt），
    避免把普通 rootfs 误判为 sosreport。
    """
    root = Path(path).expanduser()
    if not root.is_dir():
        return False
    if not (root / "etc" / "apt").is_dir():
        return False
    if (root / "sos_commands").is_dir():
        return True
    version = root / "version.txt"
    if version.is_file():
        try:
            return "sosreport" in version.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
    return False


def dpkg_l_path(root: Path) -> Path:
    return Path(root) / DPKG_L_REL


def _is_dpkg_l_row(line: str) -> bool:
    """数据行形如 'ii  name …' / 'iHR name …'。

    首字符为期望状态（小写），第二字符为当前状态（可能大写，如 iH），
    第三字符为错误标志（空格或大写字母）。
    """
    return (
        len(line) > 3
        and line[0].islower()
        and line[1].isalpha()
        and (line[2] == " " or line[2].isupper())
    )


def parse_dpkg_l(text: str) -> Tuple[List[Dict[str, str]], List[str]]:
    """解析 dpkg -l 输出，返回 (已安装记录, 警告)。

    记录字段：package / version / architecture / description。
    包名带 :arch 后缀（Multi-Arch 显示）时剥离，架构列才是真实架构。
    """
    records: List[Dict[str, str]] = []
    skipped: Dict[str, int] = {}
    bad_lines = 0
    duplicates: List[str] = []
    seen = set()
    in_body = False
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if not in_body:
            # 表头以 +++-=== 分隔行结束；找不到表头时兼容直接解析数据行
            if line.startswith("+++-"):
                in_body = True
                continue
            if not _is_dpkg_l_row(line):
                continue
            in_body = True
        if not line.strip():
            continue
        if not _is_dpkg_l_row(line):
            bad_lines += 1
            continue
        status = line[:2]
        parts = line[3:].split(None, 3)
        if len(parts) < 3:
            bad_lines += 1
            continue
        name, version, arch = parts[0], parts[1], parts[2]
        description = parts[3].strip() if len(parts) > 3 else ""
        if status != "ii":
            skipped[status] = skipped.get(status, 0) + 1
            continue
        if ":" in name:
            # Multi-Arch 显示后缀；架构列与后缀不一致时以后缀为准的情况
            # 在 dpkg -l 中不会出现，直接剥离即可
            name = name.split(":", 1)[0]
        key = (name, arch)
        if key in seen:
            duplicates.append("%s:%s" % key)
            continue
        seen.add(key)
        records.append(
            {
                "package": name,
                "version": version,
                "architecture": arch,
                "description": description,
            }
        )
    warnings: List[str] = []
    if skipped:
        detail = "、".join("%s %d 个" % (code, count) for code, count in sorted(skipped.items()))
        warnings.append("dpkg -l 中非已安装（ii）状态的包未纳入基线：%s" % detail)
    if bad_lines:
        warnings.append("dpkg -l 中有 %d 行无法解析，已跳过" % bad_lines)
    if duplicates:
        warnings.append(
            "dpkg -l 中重复的包/架构条目已去重：%s" % "、".join(duplicates[:10])
        )
    return records, warnings


def build_status_text(records: Sequence[Dict[str, str]]) -> str:
    """把 dpkg -l 记录渲染为简化 dpkg status（Deb822 段落）。"""
    blocks: List[str] = []
    for rec in records:
        lines = [
            "Package: %s" % rec["package"],
            "Status: install ok installed",
            "Version: %s" % rec["version"],
            "Architecture: %s" % (rec["architecture"] or "all"),
        ]
        description = (rec.get("description") or "").strip()
        if description:
            lines.append("Description: %s" % description)
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def read_os_release(root: Path) -> Dict[str, str]:
    """读取 sosreport 里的 etc/os-release（缺失时返回空字典）。"""
    path = Path(root) / "etc" / "os-release"
    if not path.is_file():
        return {}
    info: Dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        info[key.strip()] = value.strip().strip('"').strip("'")
    return info


def read_hostname(root: Path) -> str:
    """读取 sosreport 的主机名（顶层 hostname 通常是指向 sos_commands 的软链）。"""
    path = Path(root) / "hostname"
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[0].strip()
    except (OSError, IndexError):
        return ""


def status_bytes_from_sosreport(root: Path) -> Tuple[bytes, Dict[str, object]]:
    """从 sosreport 目录重建 status 字节流与摘要信息。"""
    root = Path(root).expanduser()
    path = dpkg_l_path(root)
    if not path.is_file():
        raise KylinPkgError("sosreport 中缺少 %s（无法重建 dpkg 基线）" % DPKG_L_REL)
    text = path.read_text(encoding="utf-8", errors="replace")
    records, warnings = parse_dpkg_l(text)
    if not records:
        raise KylinPkgError("sosreport 的 dpkg -l 中没有已安装（ii）包记录")
    archs = sorted({rec["architecture"] for rec in records if rec["architecture"] != "all"})
    os_info = read_os_release(root)
    info: Dict[str, object] = {
        "hostname": read_hostname(root),
        "os_name": os_info.get("PRETTY_NAME") or os_info.get("NAME", ""),
        "os_version": os_info.get("VERSION_ID", ""),
        "installed_count": len(records),
        "architectures": archs,
        "warnings": warnings,
    }
    return build_status_text(records).encode("utf-8"), info


def inspect_sosreport(root: Path) -> Dict[str, object]:
    """生成 sosreport 摘要（GUI 导入预览与 bundle inspect 共用）。"""
    root = Path(root).expanduser()
    if not is_sosreport_dir(root):
        raise KylinPkgError("不是 sosreport 解包目录（需要 etc/apt 与 sos_commands）：%s" % root)
    if not (root / "etc" / "apt").is_dir():
        raise KylinPkgError("sosreport 中缺少 etc/apt")
    _data, info = status_bytes_from_sosreport(root)
    info["path"] = str(root.resolve())
    return info
