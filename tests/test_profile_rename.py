# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""profile 改名与改架构的功能测试。"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from kylinpkg import baseline, history, profile
from kylinpkg.config import State
from kylinpkg.util import KylinPkgError


def _write_sources(path: Path, repo: Path) -> Path:
    path.write_text(
        "deb [trusted=yes] file:%s ./\n" % repo, encoding="utf-8"
    )
    return path


def _write_status(path: Path, arch: str = "amd64") -> Path:
    path.write_text(
        "Package: libc6\n"
        "Status: install ok installed\n"
        "Architecture: %s\n"
        "Version: 2.31-1\n"
        "Description: libc\n" % arch,
        encoding="utf-8",
    )
    return path


class ProfileRenameTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kylinpkg-rename-")
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.state = State(root / "state").ensure()
        self.repo = root / "repo"
        self.repo.mkdir()
        sources = _write_sources(root / "sources.list", self.repo)
        profile.import_profile(
            self.state, "old", sources_files=[sources], architectures=["amd64"]
        )

    def _seed_root_cache(self, name: str = "old") -> Path:
        """模拟已生成隔离 apt 索引，验证改名会一并迁移。"""
        marker = self.state.roots_dir / name / "amd64" / "var/lib/apt/lists" / "index"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("cached", encoding="utf-8")
        return marker

    def test_rename_moves_dirs_and_keeps_previous_name(self):
        self._seed_root_cache()
        meta = profile.rename_profile(self.state, "old", "new")

        self.assertFalse(self.state.profile_dir("old").exists())
        self.assertTrue((self.state.profile_dir("new") / "profile.json").is_file())
        self.assertTrue(
            (self.state.roots_dir / "new" / "amd64" / "var/lib/apt/lists" / "index").is_file()
        )
        self.assertFalse((self.state.roots_dir / "old").exists())
        # name 返回当前有效名（目录名），旧名记入 previous_names
        self.assertEqual(meta["name"], "new")
        self.assertEqual(meta["previous_names"], ["old"])
        self.assertIn("renamed_at", meta)
        # 磁盘上的 profile.json 保留创建时的原名，供溯源
        on_disk = json.loads(
            (self.state.profile_dir("new") / "profile.json").read_text(encoding="utf-8")
        )
        self.assertEqual(on_disk["name"], "old")

    def test_rename_refuses_existing_target(self):
        root = Path(self._tmp.name)
        other = _write_sources(root / "other.list", self.repo)
        profile.import_profile(self.state, "taken", sources_files=[other], architectures=["amd64"])
        with self.assertRaises(KylinPkgError) as ctx:
            profile.rename_profile(self.state, "old", "taken")
        self.assertIn("已存在", str(ctx.exception))
        # 原 profile 与目标 profile 都还在
        self.assertTrue((self.state.profile_dir("old") / "profile.json").is_file())
        self.assertTrue((self.state.profile_dir("taken") / "profile.json").is_file())

    def test_rename_force_overwrites_target(self):
        root = Path(self._tmp.name)
        other = _write_sources(root / "other.list", self.repo)
        profile.import_profile(self.state, "taken", sources_files=[other], architectures=["amd64"])
        profile.rename_profile(self.state, "old", "taken", force=True)
        self.assertFalse(self.state.profile_dir("old").exists())
        self.assertEqual(
            profile.load_profile(self.state, "taken")["previous_names"], ["old"]
        )

    def test_rename_same_name_is_noop(self):
        before = profile.load_profile(self.state, "old")
        after = profile.rename_profile(self.state, "old", "old")
        self.assertEqual(before["name"], after["name"])
        self.assertNotIn("previous_names", after)

    def test_rename_rejects_invalid_name(self):
        with self.assertRaises(KylinPkgError):
            profile.rename_profile(self.state, "old", "../evil")
        self.assertTrue(self.state.profile_dir("old").is_dir())

    def test_rename_updates_history_references(self):
        history.record_task(
            self.state,
            {"id": "t-1", "profile": "old", "status": "ok", "requested": ["libc6"]},
        )
        profile.rename_profile(self.state, "old", "new")
        entry = history.list_tasks(self.state)[0]
        self.assertEqual(entry["profile"], "new")
        self.assertEqual(entry["profile_previous"], ["old"])


class ProfileArchTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kylinpkg-arch-")
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.state = State(root / "state").ensure()
        repo = root / "repo"
        repo.mkdir()
        sources = _write_sources(root / "sources.list", repo)
        profile.import_profile(
            self.state, "p", sources_files=[sources], architectures=["amd64"]
        )

    def test_update_architectures_normalizes(self):
        meta = profile.update_architectures(self.state, "p", ["AArch64"])
        self.assertEqual(meta["architectures"], ["arm64"])

    def test_update_architectures_multiple_and_dedup(self):
        meta = profile.update_architectures(self.state, "p", ["amd64", "i386", "amd64"])
        self.assertEqual(meta["architectures"], ["amd64", "i386"])

    def test_update_architectures_rejects_all_only(self):
        with self.assertRaises(KylinPkgError):
            profile.update_architectures(self.state, "p", ["all"])
        # 失败后原架构保持不变
        self.assertEqual(
            profile.load_profile(self.state, "p")["architectures"], ["amd64"]
        )

    def test_arch_hint_warning_recomputed(self):
        """源限定 arm64 但目标改 amd64 时，应出现架构无交集的警告。"""
        sources = self.state.profile_dir("p") / "sources.list"
        sources.write_text(
            "deb [arch=arm64 trusted=yes] file:/nonexistent ./\n", encoding="utf-8"
        )
        profile.write_profile_file(
            self.state, "p", "sources.list", sources.read_text(encoding="utf-8")
        )
        meta = profile.update_architectures(self.state, "p", ["amd64"])
        self.assertTrue(
            any("没有交集" in str(w) for w in meta["warnings"]),
            meta["warnings"],
        )

    def test_incompatible_baseline_requires_unbind(self):
        status = Path(self._tmp.name) / "status"
        _write_status(status, "arm64")
        baseline.import_baseline(self.state, "b-arm", status_file=status)
        # 先把 profile 改成 arm64 才允许绑定 arm64 基线
        profile.update_architectures(self.state, "p", ["arm64"])
        profile.bind_baseline(self.state, "p", "b-arm")

        with self.assertRaises(KylinPkgError) as ctx:
            profile.update_architectures(self.state, "p", ["amd64"])
        self.assertIn("基线", str(ctx.exception))
        self.assertEqual(
            profile.load_profile(self.state, "p")["architectures"], ["arm64"]
        )

        meta = profile.update_architectures(
            self.state, "p", ["amd64"], allow_unbind=True
        )
        self.assertEqual(meta["architectures"], ["amd64"])
        self.assertIsNone(meta["baseline"])

    def test_unavailable_baseline_requires_unbind(self):
        meta = profile.load_profile(self.state, "p")
        meta["baseline"] = "missing-baseline"
        (self.state.profile_dir("p") / "profile.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8"
        )
        with self.assertRaises(KylinPkgError):
            profile.update_architectures(self.state, "p", ["amd64", "i386"])
        result = profile.update_architectures(
            self.state, "p", ["amd64", "i386"], allow_unbind=True
        )
        self.assertEqual(result["architectures"], ["amd64", "i386"])
        self.assertIsNone(result["baseline"])


if __name__ == "__main__":
    unittest.main()
