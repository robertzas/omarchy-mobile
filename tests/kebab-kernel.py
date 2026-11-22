#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host assertions for an explicitly supplied kebab kernel build."""

import hashlib
import json
import os
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools/lib"))
from kebab_npu.fdt import cells, parse_fdt, strings, text

KERNEL = pathlib.Path(os.environ.get("KEBAB_KERNEL_DIR", ""))
OUTPUT = pathlib.Path(os.environ.get("KEBAB_KERNEL_OUT", ""))
DTB = OUTPUT / "arch/arm64/boot/dts/qcom/sm8250-oneplus-kebab.dtb"
HAVE_BUILD = bool(os.environ.get("KEBAB_KERNEL_DIR") and os.environ.get("KEBAB_KERNEL_OUT"))


@unittest.skipUnless(HAVE_BUILD, "set KEBAB_KERNEL_DIR and KEBAB_KERNEL_OUT")
class KebabKernelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nodes = parse_fdt(DTB)
        cls.config = (OUTPUT / ".config").read_text()

    def test_identity_and_minimal_enabled_set(self):
        self.assertEqual(strings(self.nodes["/"]["compatible"]),
                         ["oneplus,kebab", "qcom,sm8250", "qcom,kona"])
        self.assertEqual(text(self.nodes["/"], "model"), "OnePlus 8T")
        enabled = {path for path, props in self.nodes.items()
                   if props.get("status") in (b"okay\0", b"ok\0")}
        self.assertEqual(enabled, {
            "/soc@0/geniqup@ac0000",
            "/soc@0/geniqup@ac0000/serial@a90000",
            "/soc@0/ufshc@1d84000",
            "/soc@0/phy@1d87000",
            "/soc@0/phy@88e3000",
            "/soc@0/usb@a6f8800",
        })
        self.assertEqual(text(self.nodes["/soc@0/usb@a6f8800/usb@a600000"], "dr_mode"),
                         "peripheral")
        for path in ("/soc@0/remoteproc@17300000", "/soc@0/remoteproc@8300000",
                     "/soc@0/remoteproc@5c00000", "/soc@0/display-subsystem@ae00000"):
            self.assertEqual(text(self.nodes[path], "status"), "disabled")

    def test_stock_reserved_memory_and_npu_carveout(self):
        expected = {
            "memory@80b00000": [0, 0x80B00000, 0, 0xCD00000],
            "memory@8dc00000": [0, 0x8DC00000, 0, 0x500000],
            "memory@8e100000": [0, 0x8E100000, 0, 0x100000],
            "memory@8e200000": [0, 0x8E200000, 0, 0x10000],
            "memory@8e210000": [0, 0x8E210000, 0, 0xA000],
            "memory@8e21a000": [0, 0x8E21A000, 0, 0x2000],
            "memory@8e300000": [0, 0x8E300000, 0, 0x500000],
            "memory@8e800000": [0, 0x8E800000, 0, 0x500000],
            "memory@8ed00000": [0, 0x8ED00000, 0, 0x500000],
            "memory@8f200000": [0, 0x8F200000, 0, 0x1400000],
            "memory@90600000": [0, 0x90600000, 0, 0x1500000],
            "memory@91b00000": [0, 0x91B00000, 0, 0x2500000],
            "memory@94000000": [0, 0x94000000, 0, 0x100000],
            "memory@94100000": [0, 0x94100000, 0, 0x4600000],
            "memory@9c000000": [0, 0x9C000000, 0, 0x2300000],
        }
        for name, reg in expected.items():
            path = "/reserved-memory/" + name
            self.assertEqual(cells(self.nodes[path]["reg"]), reg, path)
            self.assertIn("no-map", self.nodes[path], path)
        self.assertEqual(cells(self.nodes["/reserved-memory/ramoops@b0000000"]["reg"]),
                         [0, 0xB0000000, 0, 0x400000])

    def test_npu_node_is_absent_or_statically_disabled(self):
        path = "/soc@0/qcom,msm_npu@9900000"
        pas_path = "/soc@0/npu-pas@9800000"
        power_path = "/soc@0/npu-power@9980000"
        if path not in self.nodes:
            self.assertNotEqual(os.environ.get("KEBAB_NPU_REQUIRE_NODE"), "1")
            return
        self.assertEqual(text(self.nodes[power_path], "status"), "disabled")
        self.assertEqual(cells(self.nodes[power_path]["reg"])[:8],
                         [0, 0x9980000, 0, 0x10000, 0, 0x9810000, 0, 0x100])
        self.assertEqual(strings(self.nodes[power_path]["clock-names"]),
                         ["cfg_ahb", "axi", "bi_tcxo"])
        props = self.nodes[path]
        self.assertEqual(text(props, "status"), "disabled")
        self.assertEqual(text(self.nodes[pas_path], "status"), "disabled")
        self.assertEqual(cells(self.nodes[pas_path]["memory-region-size"]), [0x500000])
        self.assertEqual(cells(self.nodes[pas_path]["reg"]), [
            0, 0x9800000, 0, 0x800000,
            0, 0x9900000, 0, 0x20000,
            0, 0x99F0000, 0, 0x10000,
            0, 0x9980000, 0, 0x10000,
            0, 0x1F40000, 0, 0x40000,
        ])
        self.assertEqual(strings(self.nodes[pas_path]["reg-names"]),
                         ["pil", "tcm", "core", "cc", "tcsr"])
        iommus = cells(props["iommus"])
        self.assertEqual(len(iommus), 18)
        self.assertEqual([iommus[index] for index in range(1, 18, 3)],
                         [0x1081, 0x1082, 0x10A1, 0x10A2, 0x10C1, 0x10C2])
        self.assertEqual([iommus[index] for index in range(2, 18, 3)], [0x400] * 6)
        interrupts = cells(props["interrupts"])
        self.assertEqual(len(interrupts), 12)
        self.assertEqual([interrupts[index] for index in (1, 4, 7, 10)],
                         [364, 366, 368, 365])
        self.assertIn("qcom,compute-cb", props)

    @unittest.skipUnless(os.environ.get("KEBAB_NPU_ATTENDED_DTB") == "1",
                         "set KEBAB_NPU_ATTENDED_DTB=1 to check the attended DT")
    def test_attended_dtb_enables_only_npu_nodes(self):
        nodes = parse_fdt(OUTPUT / "arch/arm64/boot/dts/qcom/sm8250-oneplus-kebab-npu.dtb")
        for path in ("/soc@0/npu-power@9980000", "/soc@0/npu-pas@9800000",
                     "/soc@0/qcom,msm_npu@9900000"):
            self.assertEqual(text(nodes[path], "status"), "okay")
        for path in ("/soc@0/remoteproc@17300000", "/soc@0/remoteproc@8300000",
                     "/soc@0/remoteproc@5c00000", "/soc@0/display-subsystem@ae00000"):
            self.assertEqual(text(nodes[path], "status"), "disabled")

    def test_first_light_config_and_matching_modules(self):
        required = (
            "CONFIG_KEXEC=y", "CONFIG_DEVTMPFS=y", "CONFIG_EXT4_FS=y",
            "CONFIG_SCSI_UFS_QCOM=y", "CONFIG_USB_DWC3_QCOM=y",
            "CONFIG_USB_CONFIGFS=y", "CONFIG_QCOM_WDT=y", "CONFIG_ARM_SMMU=y",
            "CONFIG_ARM_SMMU_QCOM=y", "CONFIG_IOMMU_DMA=y",
            "CONFIG_QCOM_Q6V5_PAS=m", "CONFIG_DMABUF_HEAPS_CMA=y",
            "CONFIG_SM_DISPCC_8250=y", "# CONFIG_QCOM_FASTRPC is not set",
        )
        for option in required:
            self.assertIn(option + "\n", self.config)
        for artifact in (
            "arch/arm64/boot/Image.gz", "vmlinux", "Module.symvers",
            "drivers/remoteproc/qcom_q6v5_pas.ko", "drivers/soc/qcom/mdt_loader.ko",
        ):
            self.assertTrue((OUTPUT / artifact).is_file(), artifact)
        head = subprocess.check_output(["git", "-C", str(KERNEL), "rev-parse", "--short=12", "HEAD"],
                                       text=True).strip()
        self.assertIn(f"g{head}", (OUTPUT / "include/config/kernel.release").read_text())

    def test_npu_modules_match_provenance_and_pinned_toolchain(self):
        self.assertIn("CONFIG_CLANG_VERSION=220002\n", self.config)
        provenance = json.loads((ROOT / "device/kebab/npu/provenance.json").read_text())
        modules = {
            "npu-power": "npu/npu-power.ko",
            "npu-pas": "npu/npu-pas.ko",
            "msm_npu": "npu/msm_npu.ko",
        }
        for name, relative in modules.items():
            path = OUTPUT / relative
            self.assertTrue(path.is_file(), relative)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, provenance["clean_modules"][name]["module_sha256"])
            info = subprocess.check_output(["modinfo", str(path)], text=True)
            self.assertIn("license:        GPL v2", info)
            head = subprocess.check_output(["git", "-C", str(KERNEL), "rev-parse", "--short=12", "HEAD"],
                                           text=True).strip()
            self.assertIn(f"vermagic:       7.3.0-rc6-omamobile-push1-g{head}", info)
            self.assertNotIn("\nalias:", info)
        manifest = KERNEL / "drivers/misc/msm_npu/provenance.json"
        self.assertEqual(hashlib.sha256(manifest.read_bytes()).hexdigest(),
                         provenance["clean_modules"]["msm_npu"]["provenance_sha256"])
        imported = json.loads(manifest.read_text())
        self.assertEqual(imported["file_count"], 22)
        self.assertEqual(len(imported["files"]), 22)
        for source in (KERNEL / "drivers/misc/msm_npu").glob("*.c"):
            text_source = source.read_text()
            self.assertNotIn("of_changeset", text_source)
            self.assertNotIn("platform_device_register", text_source)
        self.assertFalse((KERNEL / "drivers/misc/msm_npu/npu-regs.ko").exists())
        probe = OUTPUT / "npu/msm-npu-probe"
        self.assertTrue(probe.is_file())
        self.assertEqual(hashlib.sha256(probe.read_bytes()).hexdigest(),
                         provenance["clean_modules"]["msm_npu"]["native_probe_sha256"])
        dynamic = subprocess.check_output(["readelf", "-d", str(probe)], text=True)
        self.assertNotIn("NEEDED", dynamic)
        pas_tests = KERNEL / "drivers/soc/qcom/kebab-npu-pas/tests/run-host-tests.sh"
        result = subprocess.run([str(pas_tests)], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("All 51 parser tests passed", result.stdout + result.stderr)
        self.assertIn("All 64 HFI parser tests passed", result.stdout + result.stderr)
        pas_source = (KERNEL / "drivers/soc/qcom/kebab-npu-pas/npu-pas-main.c").read_text()
        run_start = pas_source.index("static int kebab_npu_pas_run(")
        run = pas_source[run_start:pas_source.index("\nstatic int kebab_npu_pas_probe(", run_start)]
        self.assertLess(run.index("kebab_npu_pas_check_idle(npu);"),
                        run.index("kebab_npu_pas_load_segments(npu, &image);"))
        self.assertLess(run.index("kebab_npu_pas_load_segments(npu, &image);"),
                        run.index("qcom_pas_init_image("))
        self.assertLess(run.index("qcom_pas_mem_setup("),
                        run.index("kebab_npu_pas_hfi_prepare(npu);"))
        self.assertLess(run.index("kebab_npu_pas_hfi_prepare(npu);"),
                        run.index("qcom_pas_auth_and_reset(npu->pas_id);"))
        self.assertLess(run.index("qcom_pas_auth_and_reset(npu->pas_id);"),
                        run.index("kebab_npu_pas_verify_reset_release(npu);"))
        self.assertLess(run.index("kebab_npu_pas_verify_reset_release(npu);"),
                        run.index("kebab_npu_pas_wait_ready(npu);"))
        self.assertIn("KEBAB_NPU_FW_MAIN_READY", pas_source)
        self.assertIn("KEBAB_NPU_FW_STACK_CORRUPT", pas_source)
        self.assertIn("gpr_wait * 1000", pas_source)
        self.assertIn("PROBE_FORCE_SYNCHRONOUS", pas_source)
        power_source = (KERNEL / "drivers/clk/qcom/kebab-npu-power/npu-power.c").read_text()
        self.assertIn("kebab_npu_hold_cc_reset", power_source)
        self.assertIn("PROBE_FORCE_SYNCHRONOUS", power_source)

    def test_print_build_manifest(self):
        for artifact in ("arch/arm64/boot/Image.gz",
                         "arch/arm64/boot/dts/qcom/sm8250-oneplus-kebab.dtb", ".config"):
            digest = hashlib.sha256((OUTPUT / artifact).read_bytes()).hexdigest()
            print(f"{artifact}: sha256={digest}", file=sys.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
