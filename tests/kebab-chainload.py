#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline fixtures for kebab's stage-2 DT and slot-suffix handling."""

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
STAGE2 = ROOT / "device/kebab/chainload/stage2-dtb.py"
RESOLVER = ROOT / "device/kebab/chainload/resolve-slot-suffix.sh"
DTC = shutil.which("dtc")


def dtc(source, output, input_format="dts", output_format="dtb"):
    subprocess.run(
        [DTC, "-q", "-I", input_format, "-O", output_format, "-o", str(output), "-"],
        input=source,
        text=True,
        check=True,
        capture_output=True,
    )


def decompile(path):
    return subprocess.run(
        [DTC, "-q", "-I", "dtb", "-O", "dts", str(path)],
        text=True,
        check=True,
        capture_output=True,
    ).stdout


def board(compatible="oneplus,kebab", model="OnePlus 8T", live=False,
          framebuffer=True, simple_framebuffer=True, extra_memory=False):
    memory = (
        "\tmemory {\n"
        '\t\tdevice_type = "memory";\n'
        "\t\treg = <0x00 0x80000000 0x01 0x00>;\n"
        "\t};\n"
        if live else
        "\tmemory@a0000000 {\n"
        '\t\tdevice_type = "memory";\n'
        "\t\treg = <0x00 0xa0000000 0x00 0x00>;\n"
        "\t};\n"
    )
    if extra_memory:
        memory += (
            "\tmemory@dead0000 {\n"
            '\t\tdevice_type = "memory";\n'
            "\t\treg = <0x00 0xdead0000 0x00 0x1000>;\n"
            "\t};\n"
        )
    reservation = ""
    if framebuffer:
        reservation = (
            "\treserved-memory {\n"
            "\t\t#address-cells = <0x02>;\n"
            "\t\t#size-cells = <0x02>;\n"
            "\t\tranges;\n"
            "\t\tframebuffer_mem: memory@9c000000 {\n"
            "\t\t\treg = <0x00 0x9c000000 0x00 0x2300000>;\n"
            "\t\t\tno-map;\n"
            "\t\t};\n"
            "\t};\n"
        )
    simple = ""
    if simple_framebuffer:
        simple = (
            "\t\tframebuffer@9c000000 {\n"
            '\t\t\tcompatible = "simple-framebuffer";\n'
            "\t\t\treg = <0x00 0x9c000000 0x00 0x2300000>;\n"
            "\t\t\twidth = <1080>;\n"
            "\t\t\theight = <2400>;\n"
            "\t\t\tstride = <4320>;\n"
            '\t\t\tformat = "a8r8g8b8";\n'
            "\t\t};\n"
        )
    return (
        "/dts-v1/;\n/ {\n"
        f'\tmodel = "{model}";\n'
        f'\tcompatible = "{compatible}", "qcom,sm8250", "qcom,kona";\n'
        "\t#address-cells = <0x02>;\n"
        "\t#size-cells = <0x02>;\n"
        + memory + reservation + "\tchosen {\n" + simple + "\t};\n};\n"
    )


def memory_cells(source):
    match = re.search(
        r"\n\tmemory(?:@[0-9a-f]+)? \{.*?reg = <([^>]+)>;",
        source,
        re.DOTALL,
    )
    if not match:
        raise AssertionError("no root memory reg")
    return [int(cell, 0) for cell in match.group(1).split()]


class SlotSuffixTests(unittest.TestCase):
    def resolve(self, bootconfig=None, bootargs=None, packed=None):
        with tempfile.TemporaryDirectory() as directory:
            directory = pathlib.Path(directory)
            paths = []
            for name, value in (("bootconfig", bootconfig),
                                ("bootargs", bootargs), ("packed", packed)):
                path = directory / name
                if value is not None:
                    path.write_text(value)
                paths.append(str(path))
            return subprocess.run(
                [str(RESOLVER), *paths], text=True, check=True,
                capture_output=True,
            ).stdout

    def test_precedence_and_fallbacks(self):
        self.assertEqual(self.resolve(
            'androidboot.slot_suffix = "_b"\n',
            "androidboot.slot_suffix=_a\n", "_a"), "_b")
        self.assertEqual(self.resolve(
            None, "rdinit=/init androidboot.slot_suffix=_a\n", "_b"), "_a")
        self.assertEqual(self.resolve(None, "console=tty0\n", "_b"), "_b")
        self.assertEqual(self.resolve(None, "console=tty0\n", None), "")


@unittest.skipUnless(DTC, "dtc is unavailable")
class Stage2DtbTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = pathlib.Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def compile_board(self, name, **kwargs):
        path = self.directory / f"{name}.dtb"
        dtc(board(**kwargs), path)
        return path

    def transform(self, built, live, *options):
        output = self.directory / "stage2.dtb"
        result = subprocess.run(
            [sys.executable, "-I", str(STAGE2), str(built), str(live),
             str(output), *options],
            text=True, capture_output=True,
        )
        return output, result

    def test_live_memory_replaces_all_built_memory_and_simplefb_is_stable(self):
        built = self.compile_board("built", extra_memory=True)
        live = self.compile_board("live", live=True)
        output, result = self.transform(built, live, "splash", "fb")
        self.assertEqual(result.returncode, 0, result.stderr)
        source = decompile(output)
        self.assertEqual(memory_cells(source), [0, 0x80000000, 1, 0])
        self.assertNotIn("memory@dead0000", source)
        self.assertEqual(source.count('compatible = "simple-framebuffer"'), 1)
        self.assertIn("memory@9c000000", source)

    def test_simple_framebuffer_is_added_over_existing_reservation(self):
        built = self.compile_board("built-no-simplefb", simple_framebuffer=False)
        live = self.compile_board("live-for-fb", live=True)
        output, result = self.transform(built, live, "splash", "fb")
        self.assertEqual(result.returncode, 0, result.stderr)
        source = decompile(output)
        self.assertEqual(source.count('compatible = "simple-framebuffer"'), 1)
        self.assertRegex(source, r"stride = <0x10e0>")

    def test_non_kebab_live_dt_is_refused_before_output(self):
        built = self.compile_board("built-identity")
        live = self.compile_board("wrong-live", live=True,
                                  compatible="oneplus,not-kebab",
                                  model="Another phone")
        output, result = self.transform(built, live, "splash", "fb")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("root compatible is not oneplus,kebab", result.stderr)
        self.assertFalse(output.exists())

    def test_non_kebab_built_dt_is_refused(self):
        built = self.compile_board("wrong-built", compatible="oneplus,not-kebab")
        live = self.compile_board("live-identity", live=True)
        output, result = self.transform(built, live, "splash", "fb")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("root compatible is not oneplus,kebab", result.stderr)
        self.assertFalse(output.exists())

    def test_splash_requires_the_exact_framebuffer_reservation(self):
        built = self.compile_board("built-no-framebuffer", framebuffer=False,
                                   simple_framebuffer=False)
        live = self.compile_board("live-no-framebuffer", live=True)
        output, result = self.transform(built, live, "splash", "fb")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no framebuffer_mem reservation", result.stderr)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
