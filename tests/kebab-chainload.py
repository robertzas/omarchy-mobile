#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline fixtures for kebab's stage-2 DT and slot-suffix handling."""

import hashlib
import os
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
DODGE_CHAIN = ROOT / "tools/dodge-chain"
STAGE1_INIT = ROOT / "device/kebab/chainload/init"
FETCH_TOOLCHAIN = ROOT / "tools/fetch-toolchain"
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


class Stage1InitTests(unittest.TestCase):
    def run_slot_logic(self, bootconfig=None, bootargs=None, packed=None):
        with tempfile.TemporaryDirectory() as directory:
            directory = pathlib.Path(directory)
            proc = directory / "proc"
            chosen = proc / "device-tree/chosen"
            packed_root = directory / "omamobile"
            chosen.mkdir(parents=True)
            packed_root.mkdir()
            if bootconfig is not None:
                (proc / "bootconfig").write_text(bootconfig)
            if bootargs is not None:
                (chosen / "bootargs").write_text(bootargs)
            if packed is not None:
                (packed_root / "slot_suffix").write_text(packed)
            (packed_root / "cmdline").write_text("rdinit=/init console=tty0")
            lines = STAGE1_INIT.read_text().splitlines(keepends=True)
            # Execute the shipped slot-selection statements, not a second resolver.
            script = "".join(lines[20:84])
            script = script.replace("$B mount -t proc proc /proc\n", "")
            script = script.replace("B=/omamobile/busybox", "B=/usr/bin/busybox")
            script = script.replace("/proc/bootconfig", str(proc / "bootconfig"))
            script = script.replace("/proc/device-tree/chosen/bootargs", str(chosen / "bootargs"))
            script = script.replace("/omamobile/slot_suffix", str(packed_root / "slot_suffix"))
            script = script.replace("/omamobile/cmdline", str(packed_root / "cmdline"))
            script += '\nprintf "%s\\n" "$CMDLINE"\n'
            path = directory / "slot-init.sh"
            path.write_text(script)
            result = subprocess.run(["/usr/bin/busybox", "sh", str(path)],
                                    text=True, capture_output=True, check=True)
            return result.stdout.strip()

    def test_real_stage1_init_slot_precedence(self):
        self.assertIn("androidboot.slot_suffix=_b omamobile.slot_src=bootconfig",
                      self.run_slot_logic('androidboot.slot_suffix = "_b"\n',
                                          "androidboot.slot_suffix=_a\n", "_a"))
        self.assertIn("androidboot.slot_suffix=_a omamobile.slot_src=bootargs",
                      self.run_slot_logic(None, "rdinit=/init androidboot.slot_suffix=_a\n", "_b"))
        self.assertIn("androidboot.slot_suffix=_b omamobile.slot_src=packed",
                      self.run_slot_logic(None, "console=tty0\n", "_b"))
        self.assertNotIn("androidboot.slot_suffix", self.run_slot_logic(None, "console=tty0\n"))


@unittest.skipUnless(
    os.environ.get("KEBAB_CHAIN_INTEGRATION") == "1" and DTC
    and os.environ.get("KEBAB_KERNEL_DIR") and os.environ.get("KEBAB_KERNEL_OUT")
    and os.environ.get("KEBAB_STAGE1_ROOT") and shutil.which("mkbootimg")
    and shutil.which("unpack_bootimg"),
    "opt-in chain integration fixtures are unavailable",
)
class ChainImageIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="kebab-chain-image.")
        self.directory = pathlib.Path(self.temporary.name)
        self.kernel_dir = pathlib.Path(os.environ["KEBAB_KERNEL_DIR"])
        self.kernel_out = pathlib.Path(os.environ["KEBAB_KERNEL_OUT"])
        self.live = self.directory / "synthetic-live.dtb"
        dtc(board(live=True), self.live)
        self.root = pathlib.Path(os.environ["KEBAB_STAGE1_ROOT"])
        root_hash = os.environ.get("KEBAB_STAGE1_ROOT_SHA256")
        if not root_hash:
            root_hash = subprocess.run(
                [str(FETCH_TOOLCHAIN), "--digest", str(self.root)],
                text=True, capture_output=True, check=True).stdout.strip()
        self.root_hash = root_hash
        self.paths = []

    def tearDown(self):
        self.temporary.cleanup()

    def pack(self, name, *, root_hash=None, use_root=True, alpine=None, src_dir=None):
        output = self.directory / name
        environment = os.environ.copy()
        environment.update({
            "ALPINE_OFFLINE": "1",
            "ALPINE_DL": alpine or os.environ.get(
                "ALPINE_DL", str(pathlib.Path.home() / "omamobile-work/downloads/alpine")),
            "KERNEL_DIR": str(self.kernel_dir),
            "STAGE2_OUT": str(self.kernel_out),
            "CHAIN_OUT": str(output),
            "STAGE2_DTB_IN": str(self.kernel_out /
                                  "arch/arm64/boot/dts/qcom/sm8250-oneplus-kebab.dtb"),
            "STAGE2_INITRD": str(self.kernel_out / "initramfs.cpio.lz4"),
            "CHAINLOAD_DIR": str(ROOT / "device/kebab/chainload"),
            "LIVE_DTB": str(self.live),
            "CLANG_DIR": os.environ.get(
                "CLANG_DIR", str(pathlib.Path.home() / ".cache/omamobile/toolchain/clang-r596125")),
            "SOURCE_DATE_EPOCH": "0",
            "JOBS": os.environ.get("KEBAB_CHAIN_JOBS", "2"),
            "PATH": str(self.kernel_out / "scripts/dtc") + os.pathsep + environment["PATH"],
        })
        if src_dir is not None:
            environment["SRC_DIR"] = str(src_dir)
        if use_root:
            environment["STAGE1_ROOT"] = str(self.root)
            environment["STAGE1_ROOT_SHA256"] = root_hash or self.root_hash
        else:
            environment.pop("STAGE1_ROOT", None)
            environment.pop("STAGE1_ROOT_SHA256", None)
        environment.pop("IMAGE", None)
        result = subprocess.run([str(DODGE_CHAIN), "pack"], env=environment,
                                text=True, capture_output=True,
                                timeout=int(os.environ.get("KEBAB_CHAIN_PACK_TIMEOUT", "7200")))
        self.assertEqual(result.returncode, 0,
                         f"chain pack failed: {result.stdout[-1000:]} {result.stderr[-2000:]}")
        return output

    def test_two_complete_synthetic_images_are_reproducible(self):
        prebuilt1 = os.environ.get("KEBAB_CHAIN_PREBUILT1")
        prebuilt2 = os.environ.get("KEBAB_CHAIN_PREBUILT2")
        first = pathlib.Path(prebuilt1) if prebuilt1 else self.pack("run1")
        second = pathlib.Path(prebuilt2) if prebuilt2 else self.pack("run2")
        first_image = first / "images/boot-chain.img"
        second_image = second / "images/boot-chain.img"
        self.assertEqual(hashlib.sha256(first_image.read_bytes()).hexdigest(),
                         hashlib.sha256(second_image.read_bytes()).hexdigest())
        self.assertEqual(first_image.read_bytes(), second_image.read_bytes())
        header = subprocess.run(["unpack_bootimg", "--boot_img", str(first_image)],
                                text=True, capture_output=True, check=True).stdout
        self.assertIn("boot image header version: 4", header)
        self.assertIn("ramdisk size: 0", header)
        config = (first / ".config").read_text().splitlines()
        self.assertNotIn("CONFIG_SCSI_UFS_QCOM=y", config)
        self.assertNotIn("CONFIG_SCSI_UFSHCD=y", config)
        self.assertNotIn("CONFIG_IKCONFIG=y", config)
        cpio = first / "usr/initramfs_data.cpio"
        data = cpio.read_bytes()
        names = subprocess.run(["cpio", "-it", "--quiet"], input=data,
                               capture_output=True, check=True).stdout.decode().splitlines()
        required = ["omamobile/Image", "omamobile/stage2.dtb", "omamobile/initrd",
                    "omamobile/cmdline", "omamobile/slot_suffix", "omamobile/memory.reg",
                    "omamobile/busybox", "omamobile/kexec", "omamobile/lib/ld-musl-aarch64.so.1",
                    "omamobile/lib/libz.so.1", "omamobile/lib/liblzma.so.5",
                    "omamobile/lib/libzstd.so.1"]
        self.assertEqual([name for name in required if name not in names], [])

        def extract(name):
            return subprocess.run(["cpio", "-i", "--quiet", "--to-stdout", name],
                                  input=data, capture_output=True, check=True).stdout

        pairs = [
            ("omamobile/Image", self.kernel_out / "arch/arm64/boot/Image"),
            ("omamobile/stage2.dtb", first / "chain/stage2.dtb"),
            ("omamobile/initrd", self.kernel_out / "initramfs.cpio.lz4"),
            ("omamobile/memory.reg", first / "chain/memory.reg"),
            ("omamobile/cmdline", first / "chain/cmdline"),
        ]
        for name, source in pairs:
            self.assertEqual(extract(name), source.read_bytes(), name)

    def test_host_toolchain_and_tree_mkbootimg_provenance(self):
        prebuilt = os.environ.get("KEBAB_CHAIN_PROVENANCE_PREBUILT")
        if prebuilt:
            output = pathlib.Path(prebuilt)
            script = pathlib.Path(os.environ["KEBAB_CHAIN_MKBOUTIMG_PY"])
        else:
            src_dir = self.directory / "aosp"
            scripts = src_dir / "system/tools/mkbootimg"
            scripts.mkdir(parents=True)
            real = shutil.which("mkbootimg")
            script = scripts / "mkbootimg.py"
            script.write_text(
                "#!/usr/bin/python3\nimport subprocess, sys\n"
                f"subprocess.run([{real!r}, *sys.argv[1:]], check=True)\n"
            )
            output = self.pack("provenance", src_dir=src_dir)
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        expected = {
            f"mkbootimg: sha256 {digest(script)}",
            f"mkbootimg python3: sha256 {digest(pathlib.Path(shutil.which('python3')))}",
        }
        actual = set((output / "mkbootimg.provenance").read_text().splitlines())
        self.assertEqual(actual, expected)
        clang_dir = pathlib.Path(os.environ.get(
            "CLANG_DIR", str(pathlib.Path.home() / ".cache/omamobile/toolchain/clang-r596125")))
        expected = {
            f"stage1 clang: sha256 {digest(clang_dir / 'bin/clang')}",
            f"stage1 ld.lld: sha256 {digest(clang_dir / 'bin/ld.lld')}",
        }
        actual = set((output / "stage1-toolchain.provenance").read_text().splitlines())
        self.assertEqual(actual, expected)
        self.assertTrue((output / "images/boot-chain.img").is_file())

    def test_missing_minirootfs_is_refused_offline(self):
        empty = self.directory / "empty-alpine"
        empty.mkdir()
        output = self.directory / "must-not-build"
        environment = os.environ.copy()
        environment.update({
            "ALPINE_OFFLINE": "1", "ALPINE_DL": str(empty),
            "KERNEL_DIR": str(self.kernel_dir), "STAGE2_OUT": str(self.kernel_out),
            "CHAIN_OUT": str(output),
            "STAGE2_DTB_IN": str(self.kernel_out /
                                  "arch/arm64/boot/dts/qcom/sm8250-oneplus-kebab.dtb"),
            "STAGE2_INITRD": str(self.kernel_out / "initramfs.cpio.lz4"),
            "CHAINLOAD_DIR": str(ROOT / "device/kebab/chainload"),
            "LIVE_DTB": str(self.live), "JOBS": "2",
        })
        environment.pop("STAGE1_ROOT", None)
        environment.pop("STAGE1_ROOT_SHA256", None)
        environment.pop("IMAGE", None)
        result = subprocess.run([str(DODGE_CHAIN), "pack"], env=environment,
                                text=True, capture_output=True, timeout=60)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ALPINE_OFFLINE=1", result.stderr)
        self.assertFalse((output / "images/boot-chain.img").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
