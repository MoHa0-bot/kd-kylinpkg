# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mohao
import unittest
from unittest.mock import patch

from kylinpkg import resolver
from kylinpkg.util import KylinPkgError


class PackageSearchTest(unittest.TestCase):
    @patch("kylinpkg.resolver.AptRoot")
    def test_literal_filter_sort_limit_and_warnings(self, root_class):
        root = root_class.return_value
        root.run_tool.return_value = "z-lib\na-lib\na-lib\nlibc++\nW: warning\nother\n"
        result = resolver.search_packages(None, "p", "LIB", limit=2, no_update=True)
        self.assertEqual(result["packages"], ["a-lib", "libc++"])
        self.assertEqual(result["total"], 3)
        root.update.assert_called_once_with(no_update=True)
        root.run_tool.assert_called_once_with(
            "apt-cache", ["pkgnames"], timeout=180, env_extra={"LC_ALL": "C"}
        )
        self.assertEqual(resolver.search_packages(None, "p", "++")["packages"], ["libc++"])
        self.assertEqual(resolver.search_packages(None, "p", ".*")["packages"], [])

    def test_invalid_input(self):
        with self.assertRaises(KylinPkgError):
            resolver.search_packages(None, "p", "  ")
        with self.assertRaises(KylinPkgError):
            resolver.search_packages(None, "p", "lib", limit=-1)
