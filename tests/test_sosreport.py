# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
"""sosreport 导入：识别、dpkg -l 重建 status、bundle 导入与本地源增量解析验证。"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from kylinpkg import baseline, bundle, deb822, profile, resolver, sosreport
from kylinpkg.config import State
from kylinpkg.util import KylinPkgError

DPKG_L_SAMPLE = """\
Desired=Unknown/Install/Remove/Purge/Hold
| Status=Not/Inst/Conf-files/Unpacked/halF-conf/Half-inst/trig-aWait/Trig-pend
|/ Err?=(none)/Reinst-required (Status,Err: uppercase=bad)
||/ Name                                          Version                                       Architecture Description
+++-=============================================-=============================================-============-===============
ii  libfoo                                        1.0                                           amd64        test foo library
ii  libfoo:i386                                   1.0                                           i386         test foo library (32bit)
ii  linux-image-5.4.18-100-generic                5.4.18-100.1                                  amd64        kernel image
iHR wine10-w64                                    10.9.9kylin1                                  all          WINE Is Not An Emulator
rc  oldpkg                                        0.1                                           amd64        removed package
ii  broken-line-too-short                         1.0
this is not a dpkg row
"""


def _make_sosreport(root: Path, dpkg_l: str = DPKG_L_SAMPLE, sources: str = "") -> Path:
    """构造迷你 sosreport 目录。"""
    (root / "etc" / "apt" / "sources.list.d").mkdir(parents=True)
    (root / "etc" / "apt" / "preferences.d").mkdir(parents=True)
    (root / "sos_commands" / "dpkg").mkdir(parents=True)
    (root / "etc" / "os-release").write_text(
        'NAME="Kylin"\nPRETTY_NAME="Kylin V10 SP1"\nVERSION_ID="v10"\n', encoding="utf-8"
    )
    (root / "hostname").write_text("testhost\n", encoding="utf-8")
    (root / "version.txt").write_text("sosreport: 4.3\n", encoding="utf-8")
    (root / "etc" / "apt" / "sources.list").write_text(sources, encoding="utf-8")
    (root / "sos_commands" / "dpkg" / "dpkg_-l").write_text(dpkg_l, encoding="utf-8")
    return root


class DetectTest(unittest.TestCase):
    def test_detect(self):
        with tempfile.TemporaryDirectory(prefix="kylinpkg-sos-") as tmp:
            root = _make_sosreport(Path(tmp) / "sos")
            self.assertTrue(sosreport.is_sosreport_dir(root))
            self.assertFalse(sosreport.is_sosreport_dir(root / "etc"))
            self.assertFalse(sosreport.is_sosreport_dir(Path(tmp) / "missing"))
            plain = Path(tmp) / "plain"
            (plain / "etc" / "apt").mkdir(parents=True)
            self.assertFalse(sosreport.is_sosreport_dir(plain))

    def test_parse_dpkg_l(self):
        records, warnings = sosreport.parse_dpkg_l(DPKG_L_SAMPLE)
        names = [(r["package"], r["architecture"]) for r in records]
        # iH / rc 不纳入；:i386 后缀剥离；坏行跳过
        self.assertIn(("libfoo", "amd64"), names)
        self.assertIn(("libfoo", "i386"), names)
        self.assertIn(("linux-image-5.4.18-100-generic", "amd64"), names)
        self.assertNotIn(("wine10-w64", "all"), names)
        self.assertNotIn(("oldpkg", "amd64"), names)
        self.assertEqual(len(records), 3)
        text = "\n".join(warnings)
        self.assertIn("iH 1 个", text)
        self.assertIn("rc 1 个", text)
        self.assertIn("无法解析", text)

    def test_build_status_roundtrip(self):
        records, _ = sosreport.parse_dpkg_l(DPKG_L_SAMPLE)
        text = sosreport.build_status_text(records)
        paragraphs = deb822.parse_status_text(text)
        summary = deb822.status_summary(paragraphs)
        self.assertEqual(summary["installed_count"], 3)
        self.assertEqual(sorted(summary["architectures"]), ["amd64", "i386"])
        kernel_map = baseline.kernel_versions_from_status(text.encode("utf-8"))
        self.assertEqual(kernel_map, {"linux-image-5.4.18-100-generic": "5.4.18-100-generic"})

    def test_inspect(self):
        with tempfile.TemporaryDirectory(prefix="kylinpkg-sos-") as tmp:
            root = _make_sosreport(Path(tmp) / "sos")
            info = sosreport.inspect_sosreport(root)
            self.assertEqual(info["hostname"], "testhost")
            self.assertEqual(info["os_name"], "Kylin V10 SP1")
            self.assertEqual(info["installed_count"], 3)
            self.assertEqual(sorted(info["architectures"]), ["amd64", "i386"])

    def test_missing_dpkg_l(self):
        with tempfile.TemporaryDirectory(prefix="kylinpkg-sos-") as tmp:
            root = _make_sosreport(Path(tmp) / "sos")
            (root / sosreport.DPKG_L_REL).unlink()
            with self.assertRaises(KylinPkgError):
                sosreport.status_bytes_from_sosreport(root)


class ImportTest(unittest.TestCase):
    def test_import_via_bundle(self):
        with tempfile.TemporaryDirectory(prefix="kylinpkg-sos-") as tmp:
            tmp_path = Path(tmp)
            root = _make_sosreport(
                tmp_path / "sos",
                sources="deb [trusted=yes] http://example.invalid/kylin v10 main\n",
            )
            state = State(tmp_path / "state").ensure()
            info = bundle.inspect_bundle(root)
            self.assertEqual(info["kind"], "sosreport")
            self.assertEqual(info["bundle"]["hostname"], "testhost")

            result = bundle.import_bundle(state, root)
            self.assertEqual(result["kind"], "sosreport")
            self.assertEqual(result["profile"], "testhost")
            self.assertEqual(result["baseline"], "testhost-baseline")
            self.assertEqual(result["installed_count"], 3)
            self.assertTrue(result["bound"])
            self.assertEqual(sorted(result["architectures"]), ["amd64", "i386"])

            bmeta = baseline.load_meta(state, "testhost-baseline")
            self.assertEqual(bmeta["origin"]["kind"], "sosreport")
            self.assertEqual(bmeta["installed_count"], 3)
            self.assertIn("dpkg -l", "\n".join(bmeta["warnings"]))
            self.assertEqual(bmeta["kernel_version"], "5.4.18-100-generic")

            pmeta = profile.load_profile(state, "testhost")
            self.assertEqual(pmeta["baseline"], "testhost-baseline")
            self.assertEqual(len(pmeta["sources_summary"]), 1)

            # 重复导入需 --force
            with self.assertRaises(KylinPkgError):
                bundle.import_bundle(state, root)
            again = bundle.import_bundle(state, root, force=True)
            self.assertEqual(again["installed_count"], 3)

    def test_import_missing_dpkg_l(self):
        with tempfile.TemporaryDirectory(prefix="kylinpkg-sos-") as tmp:
            tmp_path = Path(tmp)
            root = _make_sosreport(
                tmp_path / "sos",
                sources="deb [trusted=yes] http://example.invalid/kylin v10 main\n",
            )
            (root / sosreport.DPKG_L_REL).unlink()
            state = State(tmp_path / "state").ensure()
            with self.assertRaises(KylinPkgError):
                bundle.import_bundle(state, root)


def _build_deb(repo_debs: Path, name: str, version: str, depends: str = "") -> None:
    """用 dpkg-deb 构造最小可索引的 deb。"""
    with tempfile.TemporaryDirectory(prefix="kylinpkg-deb-") as tmp:
        root = Path(tmp)
        control_dir = root / "DEBIAN"
        control_dir.mkdir()
        lines = [
            "Package: %s" % name,
            "Version: %s" % version,
            "Architecture: amd64",
            "Maintainer: kylinpkg-test <test@example.invalid>",
            "Description: test package %s" % name,
        ]
        if depends:
            lines.insert(3, "Depends: %s" % depends)
        (control_dir / "control").write_text("\n".join(lines) + "\n", encoding="utf-8")
        dest = repo_debs / ("%s_%s_amd64.deb" % (name, version))
        subprocess.run(
            ["dpkg-deb", "--build", str(root), str(dest)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )


@unittest.skipUnless(
    shutil.which("dpkg-deb") and shutil.which("apt-get"),
    "需要 dpkg-deb 与 apt-get",
)
class LocalRepoResolveTest(unittest.TestCase):
    """用本地 file: 源验证重建基线的增量解析行为（不依赖外网）。

    app Depends: libfoo；libfoo 已记录在 sosreport 重建的基线中：
    - 增量解析只应下载 app（已安装依赖被正确跳过）；
    - 空基线（--full）对照应下载 app + libfoo。
    """

    def test_incremental_with_rebuilt_baseline(self):
        from kylinpkg import repo as repo_mod

        with tempfile.TemporaryDirectory(prefix="kylinpkg-sos-e2e-") as tmp:
            tmp_path = Path(tmp)
            repo_dir = tmp_path / "repo"
            debs = repo_dir / "debs"
            debs.mkdir(parents=True)
            _build_deb(debs, "libfoo", "1.0")
            _build_deb(debs, "app", "1.0", depends="libfoo (>= 1.0)")
            repo_mod.build_repo(repo_dir)

            dpkg_l = (
                "Desired=Unknown/Install/Remove/Purge/Hold\n"
                "| Status=Not/Inst/Conf-files/Unpacked/halF-conf/Half-inst/trig-aWait/Trig-pend\n"
                "|/ Err?=(none)/Reinst-required (Status,Err: uppercase=bad)\n"
                "||/ Name                                          Version                                       Architecture Description\n"
                "+++-=============================================-=============================================-============-===============\n"
                "ii  libfoo                                        1.0                                           amd64        test foo library\n"
            )
            sos_dir = _make_sosreport(
                tmp_path / "sos",
                dpkg_l=dpkg_l,
                sources="deb [trusted=yes] file:%s ./\n" % repo_dir,
            )
            state = State(tmp_path / "state").ensure()
            result = bundle.import_bundle(state, sos_dir, architectures=["amd64"])
            self.assertTrue(result["bound"])

            plan = resolver.resolve(
                state, "testhost", ["app"], recommends=False, architectures=["amd64"]
            )
            names = sorted(entry.package for entry in plan.entries)
            self.assertEqual(names, ["app"])

            full = resolver.resolve(
                state,
                "testhost",
                ["app"],
                recommends=False,
                architectures=["amd64"],
                baseline_name="empty",
                no_update=True,
            )
            full_names = sorted(entry.package for entry in full.entries)
            self.assertEqual(full_names, ["app", "libfoo"])


if __name__ == "__main__":
    unittest.main()
