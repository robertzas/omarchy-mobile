#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline NPU provenance, firmware, manifest, numerics, and fake-device gates."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools/kebab-npu"
sys.path.insert(0, str(ROOT / "tools/lib"))

from kebab_npu.firmware import (
    ELF32_HDR,
    ELF32_PHDR,
    FirmwareError,
    PT_LOAD,
    QCOM_MDT_RELOCATABLE,
    RESERVED_SIZE,
    inspect_firmware,
    validate_manifest,
)
from kebab_npu.manifest import (
    ManifestError,
    make_record,
    validate_fixtures,
    validate_stack,
    write_json,
)
from kebab_npu.numerics import (
    NumericalError,
    as_float32,
    compare,
    compare_fixture,
    compare_native,
    float32_bytes,
    load_fixture,
    nchw_to_nhwc,
)

FIXTURE = ROOT / "device/kebab/npu/fixtures/conv1x1.json"
ZERO = "0" * 64


def write(path: pathlib.Path, data=b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode()
    path.write_bytes(data)
    return path


def make_firmware(directory: pathlib.Path, *, relocatable=True, split=True,
                  extra_load=False, overlap=False):
    base = 0x86900000
    sizes = [16, 32, 64, 128, 232, 0]
    phdrs = [
        (0, 0, 0, 0, 4, 0, 0, 0),
        (0, 0x1000, 0, 0, 5, 0, 0, 0),
    ]
    for index, filesz in enumerate(sizes):
        memsz = 0x1000 if index < 5 else RESERVED_SIZE - 0x5000
        flags = (QCOM_MDT_RELOCATABLE if relocatable else 0) | 5
        paddr = base if overlap and index == 1 else base + index * 0x1000
        phdrs.append((PT_LOAD, 0x2000 + index * 0x1000, 0,
                      paddr, filesz, memsz, flags, 0x1000))
    if extra_load:
        phdrs.append((PT_LOAD, 0x8000, 0, base + 0x6000, 0, 0x1000,
                      QCOM_MDT_RELOCATABLE | 5, 0x1000))
    ident = b"\x7fELF" + bytes([1, 1, 1, 0]) + bytes(8)
    header = ELF32_HDR.pack(ident, 2, 0xA4, 1, base, ELF32_HDR.size, 0, 0,
                            ELF32_HDR.size, ELF32_PHDR.size, len(phdrs), 0, 0, 0)
    write(directory / "npu.mdt", header + b"".join(ELF32_PHDR.pack(*phdr) for phdr in phdrs))
    for index in range(7):
        write(directory / f"npu.b{index:02d}", bytes([index + 1]) * phdrs[index][4])
    if not split:
        (directory / "npu.b03").unlink()


def make_dataset(root: pathlib.Path, name: str, count: int, seed: int):
    directory = root / "datasets" / name
    records = []
    for index in range(count):
        path = write(directory / f"{index}.raw", bytes([seed + index]))
        records.append(make_record(directory, path))
    manifest = directory / "manifest.json"
    write_json(manifest, {"schema": 1, "files": records})
    return {"manifest": make_record(root, manifest), "unique_count": count}


def make_stack(root: pathlib.Path):
    config = write(root / "kernel/.config", "CONFIG_TEST=y\n")
    dtb = write(root / "kernel/board.dtb", b"dtb")
    modules = {}
    for name in ("npu-power.ko", "npu-pas.ko", "msm_npu.ko", "msm-npu-probe"):
        modules[name] = make_record(root, write(root / "kernel/modules" / name, name))
    sdk = write(root / "qairt/sdk/libQnnHta.so", b"backend-2.52")
    staged = write(root / "rootfs/vendor/lib64/qairt/libQnnHta.so", sdk.read_bytes())
    net_run = write(root / "rootfs/vendor/bin/qnn-net-run", b"net-run")
    generator = write(root / "rootfs/vendor/bin/qnn-context-binary-generator", b"generator")
    extensions = write(root / "rootfs/vendor/lib64/qairt/libQnnHtaNetRunExtensions.so", b"extensions")
    linker = write(root / "rootfs/system/bin/linker64", b"linker")
    for executable in (net_run, generator, linker):
        executable.chmod(0o755)
    dma = write(root / "rootfs/vendor/lib64/libdmabufheap.so", b"dma")
    fixture = load_fixture(FIXTURE)
    expected_values = as_float32(nchw_to_nhwc(fixture["expected"], fixture["output_shape"]))
    input_values = nchw_to_nhwc(fixture["input"], fixture["input_shape"])
    runtime_args = [
        "--backend", "/vendor/lib64/qairt/libQnnHta.so",
        "--retrieve_context", "@CONTEXT@",
        "--input_list", "@INPUT_LIST@",
        "--output_dir", "@OUTPUT_DIR@",
        "--use_native_input_files", "--use_native_output_files",
        "--num_inferences=1", "--profiling_level=basic",
    ]
    models = {}
    for case, kind, calibration_count in (("conv1x1", "conv", 1), ("full_yolo", "full", 8)):
        onnx = write(root / f"models/{case}/model.onnx", f"onnx-{case}")
        context = write(root / f"models/{case}/context.bin", f"context-{case}")
        if kind == "full":
            native_input = write(root / f"models/{case}/input.raw", bytes(range(8)))
            expected = write(root / f"models/{case}/expected.raw", bytes(range(7, -1, -1)))
        else:
            native_input = write(root / f"models/{case}/input.raw", float32_bytes(input_values))
            expected = write(root / f"models/{case}/expected.raw", float32_bytes(expected_values))
        calibration = make_dataset(root, f"{case}-calibration", calibration_count, 10)
        held_out = make_dataset(root, f"{case}-held-out", 2, 100)
        models[case] = {
            "kind": kind,
            "backend": "QnnHta",
            "allow_cpu_fallback": False,
            "dtype": "float32",
            "layout": "NHWC",
            "input_dtype": "float32",
            "input_shape": [1, 2, 2, 2],
            "output_shape": [1, 2, 2, 2],
            "onnx": make_record(root, onnx),
            "context": make_record(root, context),
            "native_input": make_record(root, native_input),
            "native_cpu_output": make_record(root, expected),
            "device_output": "output/Result_0/output_0.raw",
            "runtime_args": runtime_args,
            "converter_args": ["qnn-onnx-converter", "--input_network", "model.onnx"],
            "calibration": calibration,
            "held_out": held_out,
            "tolerance": {"absolute": 0.00001, "relative": 0.00001, "correlation": 0.999},
        }
        if kind == "full":
            models[case].update(
                dtype="uint8", input_dtype="uint8",
                input_quantization={"scale": 1.0 / 255.0, "offset": 0},
            )
            metadata = write(root / f"models/{case}/head.raw.json", json.dumps({
                "Datatype": "QNN_DATATYPE_UFIXED_POINT_8",
                "Rank": 4,
                "Dimensions": [1, 2, 2, 2],
                "QuantaziationParams": {"Type": "SCALE_OFFSET", "Scale": 0.1, "Offset": -20},
            }))
            models[case]["outputs"] = [{
                "name": "head", "shape": [1, 2, 2, 2],
                "device": "output/Result_0/output_0.raw",
                "metadata_device": "output/head.raw.json",
                "runtime_metadata": make_record(root, metadata),
                "reference": models[case]["native_cpu_output"],
                "quantization": {"scale": 0.1, "offset": -20},
            }]
    manifest = {
        "schema": 1,
        "device": "kebab",
        "kernel": {
            "source_repository": "https://example.invalid/kernel",
            "source_commit": "a" * 40,
            "config": make_record(root, config),
            "dtb": make_record(root, dtb),
            "toolchain": {"version": "fixture-clang", "tree_sha256": "b" * 64},
            "modules": modules,
        },
        "qairt": {
            "version": "2.52.0.261104115025",
            "ndk_version": "r26d",
            "files": {
                "qnn-net-run": make_record(root, net_run),
                "qnn-context-binary-generator": make_record(root, generator),
                "libQnnHtaNetRunExtensions.so": make_record(root, extensions),
            },
            "backend_sdk": make_record(root, sdk),
            "backend_staged": make_record(root, staged),
        },
        "chroot": {
            "heap_alias": {"qcom,system": "system"},
            "files": {
                "linker64": make_record(root, linker),
                "libdmabufheap.so": make_record(root, dma),
            },
        },
        "models": models,
    }
    path = root / "stack.json"
    write_json(path, manifest)
    return path


FAKE_SSH = r'''#!/usr/bin/env python3
import json, os, pathlib, sys, time
script = sys.argv[-1]
log = os.environ.get("FAKE_SSH_LOG")
if log:
    with open(log, "a") as stream:
        stream.write(json.dumps(script) + "\n")
if os.environ.get("FAKE_IDENTITY_RC"):
    sys.exit(int(os.environ["FAKE_IDENTITY_RC"]))
if "exec dmesg -w" in script:
    print("fake kernel log", flush=True)
    time.sleep(30)
    sys.exit(0)
if "phase_result)" in script and os.environ.get("FAKE_PHASE_ERROR"):
    print("simulated terminal phase failure")
    sys.exit(int(os.environ["FAKE_PHASE_ERROR"]))
if "qnn-net-run" in script and os.environ.get("FAKE_QNN_RC"):
    print("simulated QNN failure")
    sys.exit(int(os.environ["FAKE_QNN_RC"]))
if "\ncat -- /run/omamobile/npu/" in script:
    sys.stdout.buffer.write(pathlib.Path(os.environ["FAKE_NATIVE_OUTPUT"]).read_bytes())
if "cat >" in script:
    sys.stdin.buffer.read()
sys.exit(0)
'''


class NpuTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="kebab-npu-test.")
        self.root = pathlib.Path(self.temporary.name)
        self.stack = make_stack(self.root)
        self.firmware = self.root / "firmware"
        make_firmware(self.firmware)
        self.firmware_manifest = self.firmware / "manifest.json"
        firmware_report = inspect_firmware(self.firmware)
        firmware_report["source"] = {
            "stock_build": "fixture-stock-build",
            "stock_image_sha256": "c" * 64,
            "extraction": "offline synthetic fixture",
        }
        write_json(self.firmware_manifest, firmware_report)
        self.fake = write(self.root / "fake-ssh", FAKE_SSH)
        self.fake.chmod(0o755)
        self.key = write(self.root / "key")
        self.hosts = write(self.root / "known_hosts")
        self.native = self.root / "models/conv1x1/expected.raw"
        self.log = self.root / "fake-ssh.jsonl"

    def tearDown(self):
        self.temporary.cleanup()

    def run_tool(self, *arguments, device=False, confirm=None, extra_env=None):
        command = [sys.executable, "-I", str(TOOL),
                   "--manifest", str(self.stack),
                   "--firmware-manifest", str(self.firmware_manifest),
                   "--work", str(self.root / "runtime"),
                   "--log-dir", str(self.root / "logs")]
        env = os.environ.copy()
        env.pop("KEBAB_NPU_FAKE_DEVICE", None)
        env.pop("KEBAB_NPU_FAKE_CONFIRM", None)
        env.pop("KEBAB_NPU_SSH_COMMAND", None)
        if device:
            command.extend(["--ssh-target", "root@fake", "--ssh-key", str(self.key),
                            "--known-hosts", str(self.hosts), "--serial-sha256", ZERO])
            env.update(KEBAB_NPU_FAKE_DEVICE="1", KEBAB_NPU_FAKE_CONFIRM=confirm,
                       KEBAB_NPU_SSH_COMMAND=str(self.fake), FAKE_SSH_LOG=str(self.log),
                       FAKE_NATIVE_OUTPUT=str(self.native))
        if extra_env:
            env.update(extra_env)
        return subprocess.run([*command, *arguments], text=True, capture_output=True, env=env)

    def remote_scripts(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_provenance_lock_and_licences(self):
        provenance = json.loads((ROOT / "device/kebab/npu/provenance.json").read_text())
        self.assertEqual(provenance["msm_npu_baseline"]["commit"],
                         "cad09e061ef6cf689a4a1e54d27562e0f042236a")
        self.assertEqual(provenance["reference_kernel"]["commit"],
                         "3c5440e9dd3c3e3b5735ad8f1b22bdfd02c707d9")
        imported = provenance["import_policy"]["currently_imported_driver_files"]
        self.assertEqual(len(imported), 22)
        self.assertEqual(len(set(imported)), 22)
        self.assertEqual(provenance["clean_modules"]["msm_npu"]["imported_file_count"], 22)
        self.assertEqual(len(provenance["excluded_sources"]), 2)
        for name, expected in provenance["licence_texts"].items():
            data = (ROOT / "device/kebab/npu/LICENSES" / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)

    def test_firmware_six_segments_bounds_and_hashes(self):
        report = inspect_firmware(self.firmware)
        self.assertEqual(len(report["segments"]), 6)
        self.assertEqual(report["linked_end"] - report["linked_base"], RESERVED_SIZE)
        validate_manifest(report, json.loads(self.firmware_manifest.read_text()))
        (self.firmware / "npu.b03").write_bytes(b"short")
        with self.assertRaises(FirmwareError):
            inspect_firmware(self.firmware)

    def test_firmware_requires_relocation_and_all_split_files(self):
        make_firmware(self.root / "fixed", relocatable=False)
        with self.assertRaisesRegex(FirmwareError, "relocation"):
            inspect_firmware(self.root / "fixed")
        make_firmware(self.root / "missing", split=False)
        with self.assertRaisesRegex(FirmwareError, "missing regular"):
            inspect_firmware(self.root / "missing")

    def test_firmware_rejects_extra_overlap_and_stale_segment_manifest(self):
        make_firmware(self.root / "extra", extra_load=True)
        with self.assertRaisesRegex(FirmwareError, "exactly six PT_LOAD"):
            inspect_firmware(self.root / "extra")
        make_firmware(self.root / "overlap", overlap=True)
        with self.assertRaisesRegex(FirmwareError, "overlaps"):
            inspect_firmware(self.root / "overlap")
        report = inspect_firmware(self.firmware)
        for key, value in (("entry", report["entry"] + 4), ("segments", [])):
            manifest = json.loads(self.firmware_manifest.read_text())
            manifest[key] = value
            with self.assertRaisesRegex(FirmwareError, f"manifest mismatch for {key}"):
                validate_manifest(report, manifest)

    def test_native_fixture_and_mismatch(self):
        result = compare_fixture(FIXTURE, self.native)
        self.assertEqual(result["correlation"], 1.0)
        fixture = load_fixture(FIXTURE)
        values = list(as_float32(nchw_to_nhwc(fixture["expected"], fixture["output_shape"])))
        values[0] += 1.0
        bad = write(self.root / "bad.raw", float32_bytes(values))
        with self.assertRaises(NumericalError):
            compare_fixture(FIXTURE, bad)

    def test_native_uint8_comparison_and_mismatch(self):
        expected = write(self.root / "expected-u8.raw", bytes(range(8)))
        actual = write(self.root / "actual-u8.raw", bytes(range(8)))
        result = compare_native(expected, actual, "uint8",
                                {"absolute": 0, "relative": 0, "correlation": 1.0})
        self.assertEqual(result["correlation"], 1.0)
        actual.write_bytes(bytes([9]) + bytes(range(1, 8)))
        with self.assertRaises(NumericalError):
            compare_native(expected, actual, "uint8",
                           {"absolute": 0, "relative": 0, "correlation": 1.0})

    def test_nonfinite_tolerances_and_undefined_correlation_are_fail_closed(self):
        fixture = load_fixture(FIXTURE)
        values = list(as_float32(nchw_to_nhwc(fixture["expected"], fixture["output_shape"])))
        values[0] += 1.0
        bad = write(self.root / "models/conv1x1/bad.raw", float32_bytes(values))
        for option in (("--absolute", "nan"), ("--absolute", "inf"), ("--relative", "inf")):
            result = self.run_tool("native", "check", "--expected", str(self.native),
                                   "--output", str(bad), *option, "--correlation", "0")
            self.assertNotEqual(result.returncode, 0, option)
            self.assertIn("invalid numerical tolerance", result.stderr)
        result = compare([1.0, 1.0], [2.0, 2.0],
                         {"absolute": 1.0, "relative": 0.0, "correlation": 0.0})
        self.assertIsNone(result["correlation"])
        with self.assertRaisesRegex(NumericalError, "correlation is undefined"):
            compare([1.0, 1.0], [2.0, 2.0],
                    {"absolute": 1.0, "relative": 0.0, "correlation": 0.1})

    def test_stack_manifest_and_stale_backend(self):
        validate_stack(self.stack)
        backend = self.root / "rootfs/vendor/lib64/qairt/libQnnHta.so"
        backend.write_bytes(b"stale-2.44")
        with self.assertRaises(ManifestError):
            validate_stack(self.stack)

    def test_non_native_runtime_is_rejected(self):
        manifest = json.loads(self.stack.read_text())
        manifest["models"]["conv1x1"]["runtime_args"].remove("--use_native_output_files")
        write_json(self.stack, manifest)
        with self.assertRaisesRegex(ManifestError, "use_native_output_files"):
            validate_stack(self.stack)

    def test_cpu_backend_and_unbound_context_or_input_are_rejected(self):
        replacements = (
            ("--backend", "/vendor/lib64/qairt/libQnnCpu.so"),
            ("--retrieve_context", "/run/other-context.bin"),
            ("--input_list", "/run/other-inputs.txt"),
            ("--output_dir", "/tmp/other-output"),
        )
        for option, value in replacements:
            manifest = json.loads(self.stack.read_text())
            args = manifest["models"]["conv1x1"]["runtime_args"]
            args[args.index(option) + 1] = value
            write_json(self.stack, manifest)
            with self.assertRaisesRegex(ManifestError, "unbound or non-HTA"):
                validate_stack(self.stack)
        manifest = json.loads(self.stack.read_text())
        manifest["models"]["conv1x1"]["runtime_args"].extend(
            ["--backend", "/vendor/lib64/qairt/libQnnHta.so"])
        write_json(self.stack, manifest)
        with self.assertRaisesRegex(ManifestError, "exactly one --backend"):
            validate_stack(self.stack)

    def test_uint8_runtime_metadata_and_duplicate_outputs_are_required(self):
        manifest = json.loads(self.stack.read_text())
        output = manifest["models"]["full_yolo"]["outputs"][0]
        output["quantization"]["scale"] = 0.2
        write_json(self.stack, manifest)
        with self.assertRaisesRegex(ManifestError, "wrong quantization scale"):
            validate_stack(self.stack)
        manifest = json.loads(self.stack.read_text())
        manifest["models"]["full_yolo"]["outputs"][0]["quantization"]["scale"] = 0.1
        outputs = manifest["models"]["full_yolo"]["outputs"]
        outputs.append(dict(outputs[0]))
        write_json(self.stack, manifest)
        with self.assertRaisesRegex(ManifestError, "duplicate output name"):
            validate_stack(self.stack)

    def test_output_and_optional_float_metadata_paths_cannot_escape(self):
        manifest = json.loads(self.stack.read_text())
        manifest["models"]["full_yolo"]["outputs"][0]["device"] = "output/../escaped.raw"
        write_json(self.stack, manifest)
        with self.assertRaisesRegex(ManifestError, "unsafe device path"):
            validate_stack(self.stack)
        manifest = json.loads(self.stack.read_text())
        full_metadata = manifest["models"]["full_yolo"]["outputs"][0]["runtime_metadata"]
        manifest["models"]["full_yolo"]["outputs"][0]["device"] = "output/Result_0/output_0.raw"
        manifest["models"]["conv1x1"]["outputs"] = [{
            "name": "output", "shape": [1, 2, 2, 2],
            "device": "output/Result_0/output.raw",
            "reference": manifest["models"]["conv1x1"]["native_cpu_output"],
            "metadata_device": "output/../escaped.json",
            "runtime_metadata": full_metadata,
        }]
        write_json(self.stack, manifest)
        with self.assertRaisesRegex(ManifestError, "unsafe device path"):
            validate_stack(self.stack)

    def test_cpu_fixture_manifest_never_claims_hta_context(self):
        stack = json.loads(self.stack.read_text())
        qairt = dict(stack["qairt"])
        qairt["backend_sdk_sha256"] = qairt["backend_staged"]["sha256"]
        chroot = dict(stack["chroot"])
        chroot.update(
            schema=1, device="kebab",
            source={"device": "fixture", "build_id": "fixture-build", "build_type": "test"},
        )
        chroot_path = self.root / "chroot.json"
        write_json(chroot_path, chroot)
        for model in stack["models"].values():
            for artifact in ("model_cpp", "model_bin", "model_library"):
                model[artifact] = make_record(self.root, write(
                    self.root / f"models/{artifact}", artifact))
            model["cpu_context"] = model["context"]
            model["hta_context"] = None
        fixture = self.root / "fixtures.json"
        write_json(fixture, {"schema": 1, "device": "kebab", "qairt": qairt,
                             "models": stack["models"]})
        validate_fixtures(fixture, chroot_path)
        fixture_data = json.loads(fixture.read_text())
        fixture_data["models"]["conv1x1"]["hta_context"] = {"claimed": True}
        write_json(fixture, fixture_data)
        with self.assertRaisesRegex(ManifestError, "claims an HTA context"):
            validate_fixtures(fixture, chroot_path)

    def test_offline_check_never_calls_ssh(self):
        result = self.run_tool("check", "--offline-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.log.exists())

    def test_fake_stage_checks_identity_on_every_connection(self):
        result = self.run_tool("stage", "--case", "conv1x1", device=True, confirm="stage")
        self.assertEqual(result.returncode, 0, result.stderr)
        scripts = self.remote_scripts()
        self.assertGreater(len(scripts), 10)
        for script in scripts:
            self.assertIn("oneplus,kebab", script)
            self.assertIn("OnePlus 8T", script)
            self.assertIn("serial-number", script)
        self.assertFalse(any("rmmod" in script for script in scripts))
        self.assertTrue(any("chmod 755" in script for script in scripts))

    def test_phase_order_and_no_rmmod_rollback(self):
        for phase in ("power", "pas", "attach"):
            result = self.run_tool("load", "--phase", phase, device=True,
                                   confirm=f"load-{phase}")
            self.assertEqual(result.returncode, 0, result.stderr)
        scripts = self.remote_scripts()
        positions = [next(index for index, script in enumerate(scripts) if name in script)
                     for name in ("npu-power.ko", "npu-pas.ko", "msm_npu.ko")]
        self.assertEqual(positions, sorted(positions))
        self.assertFalse(any("rmmod" in script for script in scripts))
        self.assertTrue(all("serial-number" in script for script in scripts))
        self.assertTrue(any("power=1 q6ss_clock=1 aop=1 rcg_restore=0 hfi=0" in script
                            and "npu-power@9980000/status" in script for script in scripts))
        self.assertTrue(any("load=1 no_init=0 pas_init=1 mem_setup=1 auth=1 hfi=1 gpr_wait=10000" in script
                            and "npu-pas@9800000/status" in script for script in scripts))
        self.assertTrue(any("attach=1 attach_notify=1" in script
                            and "qcom,msm_npu@9900000/status" in script for script in scripts))
        self.assertTrue(all("watchdog.armed" in script for script in scripts
                            if "insmod" in script))
        self.assertTrue(any("devices/9980000.npu-power/phase_result" in script
                            and "READY 0" in script for script in scripts))
        self.assertTrue(any("devices/9800000.npu-pas/phase_result" in script
                            and "READY 0" in script for script in scripts))

    def test_terminal_phase_status_failure_is_fatal(self):
        for phase, error in (("power", "62"), ("pas", "63")):
            result = self.run_tool("load", "--phase", phase, device=True,
                                   confirm=f"load-{phase}",
                                   extra_env={"FAKE_PHASE_ERROR": error})
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(f"status {error}", result.stderr)
            self.assertNotIn("phase completed", result.stdout)

    def test_identity_failure_propagates(self):
        result = self.run_tool("load", "--phase", "power", device=True,
                               confirm="load-power", extra_env={"FAKE_IDENTITY_RC": "41"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("status 41", result.stderr)

    def test_verify_checks_real_native_output(self):
        result = self.run_tool("verify", "--case", "conv1x1", device=True,
                               confirm="verify-conv1x1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("actual HTA native output matches", result.stdout)
        self.assertIn("--use_native_input_files", self.remote_scripts()[-2])
        self.assertIn("--use_native_output_files", self.remote_scripts()[-2])

    def test_nonzero_qnn_exit_is_failure(self):
        result = self.run_tool("verify", "--case", "conv1x1", device=True,
                               confirm="verify-conv1x1", extra_env={"FAKE_QNN_RC": "14"})
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("actual HTA native output matches", result.stdout)

    def test_benchmark_is_blocked_without_real_producer_and_raw_n12(self):
        result = self.run_tool("benchmark", "--case", "conv1x1", "--iterations", "1000",
                               "--n12-evidence", str(self.root / "absent.json"), device=True,
                               confirm="benchmark-conv1x1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("benchmark is blocked", result.stderr)
        self.assertFalse(self.log.exists())
        self.assertFalse((self.root / "runtime/benchmark-conv1x1.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
