#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Synthetic host-only tests for QAIRT reproduction and ELF closure."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import stat
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools/lib"))

from kebab_npu.manifest import make_record, write_json
from kebab_npu.reproduce import (
    ReproductionError,
    _check_execution_metadata,
    _converter_source_status,
    reproduce_fixtures,
    validate_elf_closure,
)


def write(path: pathlib.Path, data=b"x", executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode()
    path.write_bytes(data)
    if executable:
        path.chmod(0o755)
    return path


def external(root: pathlib.Path, path: pathlib.Path):
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def explicit(path: pathlib.Path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


MODEL_LIBRARY = r'''#!/usr/bin/env python3
import json, os, pathlib, sys
with open(os.environ["FAKE_HOST_LOG"], "a") as stream:
    stream.write(json.dumps({"tool": "library", "argv": sys.argv[1:], "cwd": os.getcwd()}) + "\n")
if os.environ.get("FAKE_SKIP_LIBRARY"):
    sys.exit(0)
if os.environ.get("FAKE_LIBRARY_RC"):
    sys.exit(int(os.environ["FAKE_LIBRARY_RC"]))
print('make CXX="clang++"')
target = sys.argv[-1]
content = os.environ.get("FAKE_LIBRARY_CONTENT")
if content is None:
    content = "x86 lib" if target == "x86_64-linux-clang" else "arm lib"
if os.environ.get("FAKE_SECOND_MISMATCH"):
    state = pathlib.Path(os.environ["FAKE_SECOND_MISMATCH"])
    count = int(state.read_text()) if state.exists() else 0
    state.write_text(str(count + 1))
    if count:
        content = "different"
output = pathlib.Path.cwd() / target / "libmodel.so"
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(content)
'''

CONVERTER = r'''#!/usr/bin/env python3
import json, os, pathlib, sys
with open(os.environ["FAKE_HOST_LOG"], "a") as stream:
    stream.write(json.dumps({"tool": "converter", "argv": sys.argv[1:]}) + "\n")
pathlib.Path("model.cpp").write_text("cpp")
pathlib.Path("model.bin").write_text("bin")
'''

CONTEXT_GENERATOR = r'''#!/usr/bin/env python3
import json, os, pathlib, sys
with open(os.environ["FAKE_HOST_LOG"], "a") as stream:
    stream.write(json.dumps({"tool": "context", "argv": sys.argv[1:]}) + "\n")
args = sys.argv[1:]
out = pathlib.Path(args[args.index("--output_dir") + 1])
out.mkdir(parents=True, exist_ok=True)
(out / "context.bin.bin").write_bytes(b"cpu context")
'''

NET_RUN = r'''#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
with open(os.environ["FAKE_HOST_LOG"], "a") as stream:
    stream.write(json.dumps({"tool": "runtime", "argv": args,
        "ld": os.environ.get("LD_LIBRARY_PATH", ""), "path": os.environ.get("PATH", "")}) + "\n")
out = pathlib.Path(args[args.index("--output_dir") + 1])
(out / "Result_0").mkdir(parents=True, exist_ok=True)
(out / "Result_0/output.raw").write_bytes(b"\x00\x00\x80\x3f")
dimensions = "[1,1,1,99]" if os.environ.get("FAKE_BAD_METADATA") else "[1,1,1,1]"
command_line = "qnn-net-run " + " ".join(args)
inferences = 10 if os.environ.get("FAKE_TEN_INFERENCES") else 1
(out / "execution_metadata.yaml").write_text(f"""---
command: {command_line}
execution_mode: synchronous
inferences_completed: {inferences}
graphs:
  - graph_name: model
    output_tensors:
    - tensor_name: output
      datatype: QNN_DATATYPE_FLOAT_32
      dimensions: {dimensions}
""")
'''

READELF = r'''#!/usr/bin/env python3
import os, pathlib, sys
path = pathlib.Path(sys.argv[-1])
name = path.name
if "-h" in sys.argv:
    print("  Class:                             ELF64")
    print("  Machine:                           AArch64")
elif "-l" in sys.argv and name == "qnn-net-run":
    interpreter = os.environ.get("FAKE_INTERPRETER", "/system/bin/linker64")
    print(f"      [Requesting program interpreter: {interpreter}]")
elif "-d" in sys.argv:
    if name == "qnn-net-run":
        needed = os.environ.get("FAKE_NEEDED", "libdep.so")
        print(f" 0x0000000000000001 (NEEDED) Shared library: [{needed}]")
        print(" 0x000000000000001d (RUNPATH) Library runpath: [$ORIGIN/../lib64]")
    elif name == "libdep.so":
        print(" 0x0000000000000001 (NEEDED) Shared library: [libc.so]")
'''


class ReproductionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="kebab-reproduce-test.")
        self.root = pathlib.Path(self.temporary.name)
        self.accepted = self.root / "accepted"
        self.qairt = self.root / "qairt"
        self.ndk = self.root / "ndk"
        self.log = self.root / "host.jsonl"
        os.environ["FAKE_HOST_LOG"] = str(self.log)
        self.host_cxx = write(self.root / "clang/bin/clang++",
                              "#!/usr/bin/env python3\nimport os,sys\n"
                              "if '-c' in sys.argv:\n    print('3.12')\n"
                              "elif '--version' in sys.argv:\n    print('clang version test')\n"
                              "else:\n    os.execv(sys.executable, [sys.executable, sys.argv[1], *sys.argv[2:]])\n",
                              executable=True)
        self.unwind = write(self.root / "clang/libunwind.so", "unwind")
        self.host_files = {}
        for name, content in (("qnn-model-lib-generator", MODEL_LIBRARY),
                              ("qnn-context-binary-generator", CONTEXT_GENERATOR),
                              ("qnn-net-run", NET_RUN),
                              ("qnn-onnx-converter", CONVERTER)):
            path = write(self.qairt / "bin/x86_64-linux-clang" / name, content, executable=True)
            self.host_files[name] = external(self.qairt, path)
        cpu = write(self.qairt / "lib/x86_64-linux-clang/libQnnCpu.so", "cpu")
        self.host_files["libQnnCpu.so"] = external(self.qairt, cpu)
        ndk_files = {}
        for name in ("libc++.so.1", "libc++abi.so.1"):
            path = write(self.ndk / "toolchains/llvm/prebuilt/linux-x86_64/lib/x86_64-unknown-linux-gnu" / name, name)
            ndk_files[name] = external(self.ndk, path)
        case = self.accepted / "models/case"
        model_cpp = write(case / "model.cpp", "cpp")
        model_bin = write(case / "model.bin", "bin")
        onnx = write(case / "model.onnx", "onnx")
        native_input = write(case / "input.raw", b"\x00\x00\x80\x3f")
        context = write(case / "cpu-context.bin", "cpu context")
        expected = write(case / "expected.raw", b"\x00\x00\x80\x3f")
        x86 = write(case / "x86_64-linux-clang/libmodel.so", "x86 lib")
        arm = write(case / "aarch64-android/libmodel.so", "arm lib")
        calibration = self.accepted / "datasets/calibration"
        first = write(calibration / "001.raw", "one")
        second = write(calibration / "000.raw", "zero")
        dataset = calibration / "manifest.json"
        write_json(dataset, {"schema": 1, "files": [
            make_record(calibration, first), make_record(calibration, second)]})
        self.model = {
            "kind": "conv",
            "dtype": "float32",
            "input_dtype": "float32",
            "input_shape": [1, 1, 1, 1],
            "output_shape": [1, 1, 1, 1],
            "model_cpp": make_record(self.accepted, model_cpp),
            "model_bin": make_record(self.accepted, model_bin),
            "onnx": make_record(self.accepted, onnx),
            "native_input": make_record(self.accepted, native_input),
            "cpu_context": make_record(self.accepted, context),
            "native_cpu_output": make_record(self.accepted, expected),
            "device_output": "output/Result_0/output.raw",
            "host_model_library": make_record(self.accepted, x86),
            "model_library": make_record(self.accepted, arm),
            "model_library_args": ["qnn-model-lib-generator", "-c", "model.cpp", "-b",
                                   "model.bin", "-l", "model", "-o", ".", "-t", "aarch64-android"],
            "converter_args": ["qnn-onnx-converter", "--input_network", "model.onnx",
                               "--output_path", "model.cpp"],
            "calibration": {"manifest": make_record(self.accepted, dataset), "unique_count": 2},
            "cpu_context_args": ["--model", "@HOST_MODEL_LIBRARY@", "--backend", "@CPU_BACKEND@",
                                 "--output_dir", "@CONTEXT_DIR@", "--binary_file", "context.bin"],
            "cpu_runtime_args": ["--backend", "@CPU_BACKEND@", "--retrieve_context", "@CPU_CONTEXT@",
                                 "--input_list", "@INPUT_LIST@", "--output_dir", "@OUTPUT_DIR@",
                                 "--use_native_input_files", "--use_native_output_files",
                                 "--num_inferences=1"],
        }
        self.site = self.root / "site"
        self.site.mkdir()
        self.manifest = {
            "models": {"case": self.model},
            "reproduction": {
                "schema": 1,
                "qairt_tree_sha256": "a" * 64,
                "ndk_tree_sha256": "b" * 64,
                "host_files": self.host_files,
                "ndk_files": ndk_files,
                "unwind": explicit(self.unwind),
                "host_cxx": explicit(self.host_cxx),
                "python": explicit(self.host_cxx),
                "python_site_packages": {"tree_sha256": "c" * 64},
            },
        }
        self.manifest_path = self.accepted / "model-fixtures.json"
        write_json(self.manifest_path, self.manifest)
        self.chroot_path = self.accepted / "chroot.json"
        write_json(self.chroot_path, {})

    def tearDown(self):
        for name in ("FAKE_HOST_LOG", "FAKE_SKIP_LIBRARY", "FAKE_LIBRARY_CONTENT",
                     "FAKE_SECOND_MISMATCH", "FAKE_BAD_METADATA", "FAKE_INTERPRETER",
                     "FAKE_TEN_INFERENCES", "FAKE_NEEDED", "FAKE_LIBRARY_RC"):
            os.environ.pop(name, None)
        self.temporary.cleanup()

    def reproduce(self, output="products", **kwargs):
        options = dict(cases=["case"], targets=["x86_64-linux-clang"])
        options.update(kwargs)
        with mock.patch("kebab_npu.reproduce.validate_fixtures", return_value=self.manifest), \
             mock.patch("kebab_npu.reproduce.tree_digest", side_effect=lambda root: {
                 self.qairt: "a" * 64, self.ndk: "b" * 64, self.site: "c" * 64}[root]):
            return reproduce_fixtures(
                self.manifest_path, self.chroot_path, self.qairt, self.ndk,
                self.unwind, self.host_cxx, self.root / output, **options)

    def test_two_clean_cpu_rebuilds_and_exact_arguments(self):
        report = self.reproduce()
        self.assertEqual(report["backend"], "QnnCpu")
        self.assertFalse(report["hta_context_generated"])
        self.assertEqual(report["rebuilds"], 2)
        self.assertEqual(json.loads((self.root / "products/report.json").read_text()), report)
        records = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(len([r for r in records if r["tool"] == "library"]), 2)
        self.assertEqual(len([r for r in records if r["tool"] == "context"]), 2)
        self.assertEqual(len([r for r in records if r["tool"] == "runtime"]), 2)
        for record in records:
            self.assertNotIn("libQnnHta", json.dumps(record))
            self.assertNotIn("ssh", json.dumps(record))
        runtime = next(r for r in records if r["tool"] == "runtime")
        self.assertIn("--use_native_input_files", runtime["argv"])
        self.assertIn("--use_native_output_files", runtime["argv"])
        self.assertIn(str(self.host_cxx.parent), runtime["path"])
        self.assertIn("runtime-lib", runtime["ld"])
        calibration = (self.root / "products/run-1/case/calibration-inputs.txt").read_text().splitlines()
        self.assertEqual([pathlib.Path(path).name for path in calibration], ["001.raw", "000.raw"])

    def test_missing_output_despite_zero_exit_is_rejected(self):
        os.environ["FAKE_SKIP_LIBRARY"] = "1"
        with self.assertRaisesRegex(ReproductionError, "left no usable libmodel.so"):
            self.reproduce()

    def test_library_and_second_run_mismatches_are_rejected(self):
        os.environ["FAKE_LIBRARY_CONTENT"] = "wrong"
        with self.assertRaisesRegex(ReproductionError, "library mismatch"):
            self.reproduce(output="wrong")
        os.environ.pop("FAKE_LIBRARY_CONTENT")
        os.environ["FAKE_SECOND_MISMATCH"] = str(self.root / "counter")
        with self.assertRaisesRegex(ReproductionError, "library mismatch|rebuilds differ"):
            self.reproduce(output="different")

    def test_bad_runtime_metadata_is_rejected(self):
        os.environ["FAKE_BAD_METADATA"] = "1"
        with self.assertRaisesRegex(ReproductionError, "wrong tensor metadata"):
            self.reproduce()

    def test_ten_inferences_and_extra_cpu_options_are_rejected(self):
        os.environ["FAKE_TEN_INFERENCES"] = "1"
        with self.assertRaisesRegex(ReproductionError, "exactly one inference"):
            self.reproduce(output="ten-inferences")
        os.environ.pop("FAKE_TEN_INFERENCES")
        self.manifest["models"]["case"]["cpu_runtime_args"].extend(
            ["--output_data_type", "native"])
        with self.assertRaisesRegex(ReproductionError, "exact native CPU command"):
            self.reproduce(output="deprecated-option")

    def test_case_and_converter_paths_cannot_escape(self):
        self.manifest["models"]["../escape"] = self.manifest["models"]["case"]
        with self.assertRaisesRegex(ReproductionError, "unsafe"):
            self.reproduce(output="case-escape", cases=["../escape"])
        self.manifest["models"]["case"]["converter_args"][-1] = "/tmp/escaped.cpp"
        with self.assertRaisesRegex(ReproductionError, "local model.cpp operand"):
            self.reproduce(output="converter-escape", cases=["case"])

    def test_two_output_metadata_must_stay_associated(self):
        model = {"dtype": "float32", "outputs": [
            {"name": "first", "shape": [1, 1, 1, 1]},
            {"name": "second", "shape": [1, 1, 1, 2]},
        ]}
        metadata = write(self.root / "two-output.yaml", """---
command: qnn-net-run
execution_mode: synchronous
inferences_completed: 1
graphs:
  - graph_name: model
    output_tensors:
    - tensor_name: first
      datatype: QNN_DATATYPE_FLOAT_32
      dimensions: [1,1,1,2]
    - tensor_name: second
      datatype: QNN_DATATYPE_FLOAT_32
      dimensions: [1,1,1,1]
""")
        with self.assertRaisesRegex(ReproductionError, "wrong tensor metadata for first"):
            _check_execution_metadata(metadata, model, [])

    def test_nonzero_host_exit_has_deterministic_error(self):
        os.environ["FAKE_LIBRARY_RC"] = "7"
        with self.assertRaisesRegex(ReproductionError, "exited 7"):
            self.reproduce(output="nonzero-exit")

    def test_converter_uses_pinned_runtime_and_reports_exact_outputs(self):
        report = self.reproduce(output="converted", include_converter=True,
                                python=str(self.host_cxx), python_site_packages=self.site)
        self.assertTrue(report["exact_converter_outputs"])
        self.assertEqual(report["converter_status"]["case"]["model_cpp"]["status"], "exact")
        records = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(len([r for r in records if r["tool"] == "converter"]), 2)

    def test_converter_only_input_list_metadata_may_differ(self):
        accepted = write(self.root / "accepted.cpp",
                         "/* x */\n\n/* Command Line used:\nqnn-onnx-converter; act_bitwidth=8; "
                         "input_list=/work/original\n*/\n")
        generated = write(self.root / "generated.cpp",
                          "/* x */\n\n/* Command Line used:\nqnn-onnx-converter; act_bitwidth=8; "
                          "input_list=/current/list\n*/\n")
        status = _converter_source_status(generated, accepted)
        self.assertFalse(status["exact"])
        self.assertIn("input_list", status["status"])
        generated.write_text(generated.read_text() + "int different;\n")
        with self.assertRaisesRegex(ReproductionError, "beyond its command metadata"):
            _converter_source_status(generated, accepted)

    def test_missing_cpu_backend_contract_is_rejected(self):
        del self.manifest["reproduction"]["host_files"]["libQnnCpu.so"]
        with self.assertRaisesRegex(ReproductionError, "required host tool hashes"):
            self.reproduce()

    def make_chroot(self):
        root = self.root / "elf"
        records = {}
        for relative in ("system/bin/linker64", "vendor/bin/qnn-net-run",
                         "vendor/bin/qnn-context-binary-generator",
                         "vendor/lib64/qairt/libQnnHta.so",
                         "vendor/lib64/qairt/libQnnHtaNetRunExtensions.so",
                         "vendor/lib64/libdmabufheap.so",
                         "vendor/lib64/libdep.so", "system/lib64/libc.so"):
            path = write(root / "rootfs" / relative, b"\x7fELF" + relative.encode())
            records[path.name] = make_record(root, path)
        manifest = root / "chroot.json"
        write_json(manifest, {"schema": 1, "device": "kebab", "files": records})
        readelf = write(self.root / "readelf", READELF, executable=True)
        return manifest, readelf

    def test_elf_interpreter_rpath_and_transitive_dependencies_close(self):
        manifest, readelf = self.make_chroot()
        report = validate_elf_closure(manifest, readelf=str(readelf))
        self.assertEqual(report["elf_files"], 8)
        self.assertTrue(report["dependencies_closed"])

    def test_missing_transitive_dependency_and_interpreter_are_rejected(self):
        manifest, readelf = self.make_chroot()
        data = json.loads(manifest.read_text())
        del data["files"]["libc.so"]
        write_json(manifest, data)
        with self.assertRaisesRegex(ReproductionError, "unresolved DT_NEEDED libc.so"):
            validate_elf_closure(manifest, readelf=str(readelf))
        manifest, readelf = self.make_chroot()
        os.environ["FAKE_INTERPRETER"] = "/system/bin/missing-linker"
        with self.assertRaisesRegex(ReproductionError, "unrecorded ELF interpreter"):
            validate_elf_closure(manifest, readelf=str(readelf))

    def test_sibling_only_dependency_is_not_implicitly_resolved(self):
        manifest, readelf = self.make_chroot()
        root = manifest.parent
        sibling = write(root / "rootfs/vendor/bin/libsibling.so", b"\x7fELFsibling")
        data = json.loads(manifest.read_text())
        data["files"]["libsibling.so"] = make_record(root, sibling)
        write_json(manifest, data)
        os.environ["FAKE_NEEDED"] = "libsibling.so"
        with self.assertRaisesRegex(ReproductionError, "unresolved DT_NEEDED libsibling.so"):
            validate_elf_closure(manifest, readelf=str(readelf))

    def test_non_elf_interpreter_and_empty_elf_set_are_rejected(self):
        manifest, readelf = self.make_chroot()
        root = manifest.parent
        linker = root / "rootfs/system/bin/linker64"
        linker.write_text("not an ELF interpreter")
        data = json.loads(manifest.read_text())
        data["files"]["linker64"] = make_record(root, linker)
        write_json(manifest, data)
        with self.assertRaisesRegex(ReproductionError, "non-ELF interpreter"):
            validate_elf_closure(manifest, readelf=str(readelf))
        empty = self.root / "empty-elf"
        data_file = write(empty / "rootfs/vendor/share/data", "data")
        manifest = empty / "chroot.json"
        write_json(manifest, {"schema": 1, "device": "kebab", "files": {
            "data": make_record(empty, data_file)}})
        with self.assertRaisesRegex(ReproductionError, "no AArch64 ELF artifacts"):
            validate_elf_closure(manifest, readelf=str(readelf))


if __name__ == "__main__":
    unittest.main(verbosity=2)
