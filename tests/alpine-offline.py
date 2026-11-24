#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline Alpine cache dependency-resolution tests."""

import ast
import contextlib
import io
import os
import pathlib
import re
import runpy
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
FETCH = ROOT / "tools/alpine-fetch.py"


def version_helpers():
    tree = ast.parse(FETCH.read_text(), filename=str(FETCH))
    names = {"INITIAL", "DIGIT", "LETTER", "SUFFIX", "SUFFIX_NO", "COMMIT", "REVISION", "END",
             "SUFFIXES", "SUFFIX_NONE"}
    body = [node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in {
                "version_tokens", "_token_compare", "version_compare", "satisfies"}
            or isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id in names
                or isinstance(target, ast.Tuple) and all(isinstance(element, ast.Name) and element.id in names
                                                         for element in target.elts)
                for target in node.targets)]
    namespace = {"re": re}
    exec(compile(ast.Module(body=body, type_ignores=[]), str(FETCH), "exec"), namespace)
    return namespace


VERSION = version_helpers()


def make_apk(directory, name, version, depends=(), provides=()):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}-{version}.apk"
    fields = [f"pkgname = {name}", f"pkgver = {version}"]
    fields += [f"depend = {item}" for item in depends]
    fields += [f"provides = {item}" for item in provides]
    data = ("\n".join(fields) + "\n").encode()
    with tarfile.open(path, "w:gz") as archive:
        info = tarfile.TarInfo(".PKGINFO")
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    return path


def make_rootfs(directory, musl="1.2.6-r2"):
    path = directory / "alpine-minirootfs-3.24.2-aarch64.tar.gz"
    installed = f"""C:Q1test
P:musl
V:{musl}
D:
p:so:libc.musl-aarch64.so.1=1

C:Q1zlib
P:zlib
V:1.3.1-r2
D:so:libc.musl-aarch64.so.1
p:so:libz.so.1=1.3.1
"""
    with tarfile.open(path, "w:gz") as archive:
        data = installed.encode()
        info = tarfile.TarInfo("lib/apk/db/installed")
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    return path


class AlpineOfflineTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="alpine-offline-test.")
        self.root = pathlib.Path(self.temporary.name)
        self.apks = self.root / "apks"
        self.apks.mkdir()
        make_rootfs(self.root)
        self.old_offline = os.environ.get("ALPINE_OFFLINE")
        os.environ["ALPINE_OFFLINE"] = "1"

    def tearDown(self):
        if self.old_offline is None:
            os.environ.pop("ALPINE_OFFLINE", None)
        else:
            os.environ["ALPINE_OFFLINE"] = self.old_offline
        self.temporary.cleanup()

    def run_fetch(self, *wanted):
        stdout, stderr = io.StringIO(), io.StringIO()
        argv = [str(FETCH), "3.24.2", str(self.apks), *wanted]
        with mock.patch.object(sys, "argv", argv), \
             mock.patch("urllib.request.urlopen", side_effect=AssertionError("network used")), \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as result:
                runpy.run_path(str(FETCH), run_name="__main__")
        return result.exception.code, stdout.getvalue(), stderr.getvalue()

    def test_transitive_virtual_and_base_dependencies_without_network(self):
        make_apk(self.apks, "a", "1.0-r0", ["b=1.0-r0", "so:libc.musl-aarch64.so.1"])
        make_apk(self.apks, "b", "1.0-r0", ["so:libz.so.1"], ["so:libb.so.1=1.0"])
        code, stdout, stderr = self.run_fetch("a")
        self.assertEqual(code, 0)
        self.assertEqual([pathlib.Path(line).name for line in stdout.splitlines()],
                         ["a-1.0-r0.apk", "b-1.0-r0.apk"])
        self.assertNotIn("musl", stdout)
        self.assertIn("offline ", stderr)

    def test_missing_dependency_and_duplicate_versions_fail(self):
        make_apk(self.apks, "a", "1.0-r0", ["missing=1.0-r0"])
        code, _, stderr = self.run_fetch("a")
        self.assertNotEqual(code, 0)
        self.assertIn("unavailable or incompatible", str(code))
        make_apk(self.apks, "a", "1.0-r1")
        code, _, stderr = self.run_fetch("a")
        self.assertNotEqual(code, 0)
        self.assertIn("multiple offline versions", str(code))

    def test_exact_minirootfs_version_mismatch_fails(self):
        make_apk(self.apks, "musl-dev", "1.2.6-r3", ["musl=1.2.6-r3"])
        code, _, stderr = self.run_fetch("musl-dev")
        self.assertNotEqual(code, 0)
        self.assertIn("musl=1.2.6-r3", str(code))

    def test_apk_version_order_and_suffixes(self):
        cases = [
            ("1.0_alpha1", "1.0", -1), ("1.0_beta1", "1.0_alpha1", 1),
            ("1.0_pre1", "1.0_beta1", 1), ("1.0_rc1", "1.0_pre1", 1),
            ("1.0", "1.0_rc1", 1), ("1.0_git1", "1.0", 1),
            ("1.0_p1", "1.0", 1), ("1.0_p1", "1.0-r1", 1),
            ("1.0-r2", "1.0-r10", -1), ("1.0a", "1.0", 1),
            ("1.0.01", "1.0.1", -1), ("1.0.02", "1.0.1", -1),
            ("1.0~abc", "1.0-r0", 1), ("1.0.1", "1.0", 1),
            ("1.0-r0", "1.0-r0", 0),
        ]
        for first, second, expected in cases:
            with self.subTest(first=first, second=second):
                self.assertEqual(VERSION["version_compare"](first, second), expected)

    def test_apk_fuzzy_constraints_and_invalid_versions(self):
        accepted = [
            ("1.0.1", "~", "1.0"), ("1.0_alpha1", "~", "1.0"),
            ("1.0-r2", "~", "1.0"), ("1.0", "~", "1.0"),
            ("1.2.6-r2", "~", "1.2.6-r2"), ("1.0", ">=", "1.0_alpha1"),
            ("1.0.1", ">~", "1.0"), ("1.0", "<~", "1.0.1"),
        ]
        for actual, operator, expected in accepted:
            with self.subTest(actual=actual, operator=operator, expected=expected):
                self.assertTrue(VERSION["satisfies"](actual, operator, expected))
        rejected = [
            ("1.0", "~", "1.0.1"), ("1.2.6-r2", "~", "1.2.6-r1"),
            ("1.0_alpha1", ">=", "1.0"),
        ]
        for actual, operator, expected in rejected:
            with self.subTest(actual=actual, operator=operator, expected=expected):
                self.assertFalse(VERSION["satisfies"](actual, operator, expected))
        for invalid in ("", "abc", "1.0_unknown1", "1.0_", "1.0-r", "1.0~", "1..0", "1.0-rc1"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                VERSION["version_tokens"](invalid)

    def test_prerelease_cannot_satisfy_release_dependency(self):
        make_apk(self.apks, "a", "1.0-r0", ["b>=1.0"])
        prerelease = make_apk(self.apks, "b", "1.0_alpha1-r0")
        code, _, _ = self.run_fetch("a")
        self.assertNotEqual(code, 0)
        self.assertIn("b>=1.0", str(code))
        prerelease.unlink()
        make_apk(self.apks, "b", "1.0-r0")
        code, stdout, _ = self.run_fetch("a")
        self.assertEqual(code, 0)
        self.assertIn("b-1.0-r0.apk", stdout)

    def test_fuzzy_dependency_uses_apk_prefix_semantics(self):
        make_apk(self.apks, "a", "1.0-r0", ["b~1.0.1"])
        older = make_apk(self.apks, "b", "1.0-r0")
        code, _, _ = self.run_fetch("a")
        self.assertNotEqual(code, 0)
        self.assertIn("b~1.0.1", str(code))
        older.unlink()
        make_apk(self.apks, "b", "1.0.1-r0")
        code, stdout, _ = self.run_fetch("a")
        self.assertEqual(code, 0)
        self.assertIn("b-1.0.1-r0.apk", stdout)

    def test_apk_filename_must_match_metadata(self):
        path = make_apk(self.apks, "a", "1.0-r0")
        path.rename(self.apks / "renamed.apk")
        code, _, stderr = self.run_fetch("a")
        self.assertNotEqual(code, 0)
        self.assertIn("filename does not match", str(code))


if __name__ == "__main__":
    unittest.main(verbosity=2)
