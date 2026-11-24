# SPDX-License-Identifier: MIT
"""Fresh, host-only QAIRT CPU reproduction and chroot ELF closure checks."""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import resource
import shlex
import signal
import stat
import subprocess
from collections import deque
from pathlib import Path

from .manifest import (
    ManifestError,
    load_json,
    model_outputs,
    validate_fixtures,
    validate_runtime_metadata,
    verify_record,
)


class ReproductionError(ValueError):
    """A host-only reproduction or ELF closure requirement failed."""


def _digest(path: Path) -> dict[str, int | str]:
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def tree_digest(root: Path) -> str:
    """Return the same deterministic file/mode/symlink digest as fetch-toolchain."""
    entries = []
    for directory, directories, files in os.walk(root):
        for name in directories + files:
            path = Path(directory) / name
            relative = os.path.relpath(path, root).encode("utf-8", "surrogateescape")
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode):
                entries.append((relative, b"l " + os.readlink(path).encode(
                    "utf-8", "surrogateescape")))
            elif stat.S_ISREG(metadata.st_mode):
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1 << 20), b""):
                        digest.update(chunk)
                executable = b"x" if metadata.st_mode & 0o111 else b"-"
                entries.append((relative, b"f " + executable + b" " + digest.hexdigest().encode()))
            elif not stat.S_ISDIR(metadata.st_mode):
                raise ReproductionError(f"unexpected file type in SDK tree: {path}")
    top = hashlib.sha256()
    for relative, description in sorted(entries):
        top.update(description + b" " + relative + b"\0")
    return top.hexdigest()


def _external(root: Path, record: dict, label: str) -> Path:
    try:
        relative = Path(record["path"])
        expected = {"bytes": record["bytes"], "sha256": record["sha256"]}
    except (KeyError, TypeError) as error:
        raise ReproductionError(f"{label} has no complete external artifact record") from error
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ReproductionError(f"{label} has an unsafe external path")
    path = (root / relative).resolve()
    if root.resolve() != path and root.resolve() not in path.parents:
        raise ReproductionError(f"{label} escapes its explicit SDK root")
    if not path.is_file() or path.is_symlink():
        raise ReproductionError(f"{label} is missing or is a symlink")
    if _digest(path) != expected:
        raise ReproductionError(f"{label} hash or size mismatch")
    return path


def _explicit_file(path: Path, record: dict, label: str) -> Path:
    if not path.is_file() or path.is_symlink():
        raise ReproductionError(f"{label} is missing or is a symlink")
    expected = {"bytes": record.get("bytes"), "sha256": record.get("sha256")}
    if _digest(path) != expected:
        raise ReproductionError(f"{label} hash or size mismatch")
    return path


def _arguments(values: list[str], replacements: dict[str, str], label: str) -> list[str]:
    if not isinstance(values, list) or not values or not all(isinstance(value, str) for value in values):
        raise ReproductionError(f"{label} is not an exact argument list")
    result = []
    for value in values:
        if value.startswith("@"):
            if value not in replacements:
                raise ReproductionError(f"{label} has unknown placeholder {value}")
            result.append(replacements[value])
        else:
            result.append(replacements.get(value, value))
    return result


def _verify_converter_arguments(args: list[str]) -> None:
    if not isinstance(args, list) or len(args) < 2 or args[0] != "qnn-onnx-converter":
        raise ReproductionError("converter args do not select qnn-onnx-converter")
    operands = args[1:]
    if len(operands) % 2:
        raise ReproductionError("converter args contain a flag or incomplete option")
    options = {}
    for index in range(0, len(operands), 2):
        option, value = operands[index:index + 2]
        if option not in {"--input_network", "--input_list", "--act_bitwidth",
                          "--weights_bitwidth", "--output_path"} or option in options:
            raise ReproductionError(f"converter has an unknown or duplicate option {option}")
        options[option] = value
    if options.get("--input_network") not in {"model.onnx", "yf224-full.onnx"}:
        raise ReproductionError("converter input network is not a recorded model operand")
    if options.get("--output_path") != "model.cpp":
        raise ReproductionError("converter output must be the local model.cpp operand")
    if "--input_list" in options and options["--input_list"] != "calib224/inputs.txt":
        raise ReproductionError("converter calibration operand is not the recorded ordered list")
    for option in ("--act_bitwidth", "--weights_bitwidth"):
        if option in options and options[option] != "8":
            raise ReproductionError(f"converter {option} must remain 8-bit")


def _bound_options(args: list[str], expected: dict[str, str], label: str) -> None:
    for option, value in expected.items():
        if any(argument.startswith(option + "=") for argument in args):
            raise ReproductionError(f"{label} must use separate {option} and value arguments")
        indices = [index for index, argument in enumerate(args) if argument == option]
        if len(indices) != 1 or indices[0] + 1 >= len(args):
            raise ReproductionError(f"{label} must contain exactly one {option}")
        if args[indices[0] + 1] != value:
            raise ReproductionError(f"{label} has an unbound {option} value")


def _run(argv: list[str], *, cwd: Path, env: dict[str, str], log: Path,
         timeout: int = 600) -> None:
    """Run one allowlisted local SDK executable without a shell or network setup."""
    log.parent.mkdir(parents=True, exist_ok=True)

    def limit_output_files():
        resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024,) * 2)

    with log.open("wb") as stream:
        process = subprocess.Popen(
            argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
            preexec_fn=limit_output_files,
        )
        try:
            returncode = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise ReproductionError(f"host tool timed out: {Path(argv[0]).name}") from error
    if log.stat().st_size > 16 * 1024 * 1024:
        raise ReproductionError(f"host tool log exceeds 16 MiB: {log}")
    if returncode:
        tail = log.read_text(errors="replace")[-2000:]
        raise ReproductionError(
            f"host tool {Path(argv[0]).name} exited {returncode}: {tail}"
        )


def _require_output(path: Path, log: Path) -> Path:
    if not path.is_file() or path.is_symlink() or not path.stat().st_size:
        tail = log.read_text(errors="replace")[-2000:] if log.exists() else "no log"
        raise ReproductionError(f"host tool left no usable {path.name}: {tail}")
    return path


def _below(root: Path, relative: Path) -> Path:
    root = root.resolve()
    path = (root / relative).resolve()
    if path == root or root not in path.parents:
        raise ReproductionError(f"generated path escapes {root}")
    return path


def _input_list_path(path: Path) -> str:
    value = str(path)
    if any(character.isspace() for character in value) or any(
            character in value for character in ":|,;"):
        raise ReproductionError(f"unsafe QAIRT input-list path: {value!r}")
    return value


def _calibration_list(root: Path, model: dict, destination: Path) -> Path:
    manifest_record = model["calibration"]["manifest"]
    manifest_path = verify_record(root, manifest_record)
    content = load_json(manifest_path)
    records = content.get("files") if isinstance(content, dict) else None
    if not isinstance(records, list) or not records:
        raise ReproductionError("calibration set has no ordered file list")
    paths = [verify_record(manifest_path.parent, record) for record in records]
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("".join(f"{_input_list_path(path)}\n" for path in paths))
    return destination


def _check_execution_metadata(path: Path, model: dict, runtime_args: list[str]) -> None:
    text = path.read_text(errors="strict")
    if len(re.findall(r"(?m)^execution_mode: synchronous\r?$", text)) != 1:
        raise ReproductionError("QAIRT CPU execution is not exactly synchronous")
    completed = re.findall(r"(?m)^inferences_completed: ([0-9]+)\r?$", text)
    if completed != ["1"]:
        raise ReproductionError("QAIRT CPU execution did not complete exactly one inference")
    commands = re.findall(r"(?m)^command: (.+)\r?$", text)
    if len(commands) != 1:
        raise ReproductionError("QAIRT CPU execution has no unique command record")
    command = shlex.split(commands[0])
    if not command or Path(command[0]).name != "qnn-net-run" or command[1:] != runtime_args:
        raise ReproductionError("QAIRT CPU execution command differs from the pinned CPU invocation")
    tensors = {}
    in_outputs = False
    current = None
    for line in text.splitlines():
        if re.fullmatch(r"    output_tensors:\s*", line):
            in_outputs = True
            current = None
            continue
        if (re.fullmatch(r"    input_tensors:\s*", line)
                or re.match(r"  - graph_name:", line)):
            in_outputs = False
            current = None
        if not in_outputs:
            continue
        named = re.fullmatch(r"    - tensor_name: (\S+)", line)
        if named:
            name = named.group(1)
            if name in tensors:
                raise ReproductionError(f"duplicate runtime output metadata for {name}")
            current = {}
            tensors[name] = current
            continue
        if current is not None:
            field = re.fullmatch(r"      ([A-Za-z_]+): (.*)", line)
            if field:
                current[field.group(1)] = field.group(2)
    expected_dtype = {
        "float32": "QNN_DATATYPE_FLOAT_32",
        "uint8": "QNN_DATATYPE_UFIXED_POINT_8",
    }[model["dtype"]]
    outputs = model_outputs(model)
    if set(tensors) != {output["name"] for output in outputs}:
        raise ReproductionError("QAIRT CPU output tensor set differs from the model declaration")
    for output in outputs:
        metadata = tensors[output["name"]]
        dimensions = "[" + ",".join(str(value) for value in output["shape"]) + "]"
        if metadata.get("dimensions") != dimensions or metadata.get("datatype") != expected_dtype:
            raise ReproductionError(f"CPU execution metadata has wrong tensor metadata for {output['name']}")


def _host_environment(qairt_root: Path, ndk_root: Path, ndk_files: dict,
                      unwind: Path, host_cxx: Path, compat: Path,
                      python=None, python_site_packages=None) -> dict[str, str]:
    cxx = _external(ndk_root, ndk_files["libc++.so.1"], "NDK libc++")
    _external(ndk_root, ndk_files["libc++abi.so.1"], "NDK libc++abi")
    compat.mkdir(parents=True, exist_ok=True)
    (compat / "libunwind.so.1").symlink_to(unwind)
    (compat / "clang++").symlink_to(host_cxx)
    environment = os.environ.copy()
    for name in ("LD_PRELOAD", "LD_AUDIT", "LD_DEBUG", "CFLAGS", "CPPFLAGS", "CXXFLAGS",
                 "LDFLAGS", "MAKEFLAGS", "CPATH", "CPLUS_INCLUDE_PATH", "C_INCLUDE_PATH",
                 "OBJC_INCLUDE_PATH", "LIBRARY_PATH", "COMPILER_PATH"):
        environment.pop(name, None)
    environment["ANDROID_NDK_ROOT"] = str(ndk_root)
    environment["QNN_SDK_ROOT"] = str(qairt_root)
    environment["PYTHONPATH"] = os.pathsep.join(
        ([str(python_site_packages)] if python_site_packages is not None else [])
        + [str(qairt_root / "lib/python")]
    )
    environment["PYTHONNOUSERSITE"] = "1"
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONHASHSEED"] = "0"
    environment["CXX"] = str(host_cxx)
    environment["SOURCE_DATE_EPOCH"] = "0"
    environment["TZ"] = "UTC"
    environment["LC_ALL"] = "en_US.UTF-8"
    environment["PATH"] = os.pathsep.join([
        str(compat), str(host_cxx.parent), str(ndk_root), "/usr/bin", "/bin",
    ])
    library_paths = [str(compat), str(qairt_root / "lib/x86_64-linux-clang"), str(cxx.parent)]
    if python_site_packages is not None and python is not None:
        library_paths.append(str(Path(python).resolve().parent.parent / "lib"))
    environment["LD_LIBRARY_PATH"] = os.pathsep.join(library_paths)
    return environment


def _targets(targets) -> tuple[str, ...]:
    allowed = {"x86_64-linux-clang", "aarch64-android"}
    result = tuple(targets or allowed)
    if not result or len(set(result)) != len(result) or any(target not in allowed for target in result):
        raise ReproductionError("targets must be unique x86_64-linux-clang/aarch64-android values")
    if "x86_64-linux-clang" not in result:
        raise ReproductionError("CPU reproduction requires the x86_64-linux-clang target")
    return tuple(target for target in ("x86_64-linux-clang", "aarch64-android") if target in result)


def _converter_source_status(generated: Path, accepted: Path) -> dict:
    actual = generated.read_bytes()
    expected = accepted.read_bytes()
    if actual == expected:
        return {"exact": True, "status": "exact", "sha256": hashlib.sha256(actual).hexdigest()}
    actual_lines = actual.splitlines(keepends=True)
    expected_lines = expected.splitlines(keepends=True)
    differing = [index for index in range(max(len(actual_lines), len(expected_lines)))
                 if (actual_lines[index] if index < len(actual_lines) else None)
                 != (expected_lines[index] if index < len(expected_lines) else None)]
    if differing != [3]:
        raise ReproductionError("converter model.cpp differs beyond its command metadata")

    def fields(line):
        result = {}
        for item in line.strip().split("; "):
            if "=" in item:
                key, value = item.split("=", 1)
                result[key] = value
        return result

    actual_fields = fields(actual_lines[3].decode())
    expected_fields = fields(expected_lines[3].decode())
    changed = {key for key in set(actual_fields) | set(expected_fields)
               if actual_fields.get(key) != expected_fields.get(key)}
    if changed != {"input_list"}:
        raise ReproductionError(f"converter model.cpp command/code differs: {sorted(changed)}")

    def canonical(lines, input_list):
        copy = list(lines)
        copy[3] = copy[3].replace(input_list.encode(), b"@CALIBRATION_LIST@", 1)
        return b"".join(copy)

    actual_canonical = canonical(actual_lines, actual_fields["input_list"])
    expected_canonical = canonical(expected_lines, expected_fields["input_list"])
    if actual_canonical != expected_canonical:
        raise ReproductionError("canonical converter model.cpp differs after input_list normalization")
    return {
        "exact": False,
        "status": "equivalent except input_list command metadata",
        "accepted_input_list": expected_fields["input_list"],
        "generated_input_list_sha256": (
            hashlib.sha256(Path(actual_fields["input_list"]).read_bytes()).hexdigest()
            if Path(actual_fields["input_list"]).is_file() else None
        ),
        "canonical_sha256": hashlib.sha256(actual_canonical).hexdigest(),
        "accepted_sha256": hashlib.sha256(expected).hexdigest(),
    }


def _one_run(manifest_path: Path, manifest: dict, qairt_root: Path, ndk_root: Path,
             unwind: Path, host_cxx: Path, run_root: Path, cases: tuple[str, ...],
             targets: tuple[str, ...], include_converter: bool, python: str,
             python_site_packages=None) -> tuple[dict, dict]:
    root = manifest_path.resolve().parent
    specification = manifest["reproduction"]
    host = {
        name: _external(qairt_root, record, f"QAIRT host {name}")
        for name, record in specification["host_files"].items()
    }
    environment = _host_environment(
        qairt_root, ndk_root, specification["ndk_files"], unwind, host_cxx,
        run_root / "runtime-lib", python=python,
        python_site_packages=python_site_packages if include_converter else None,
    )
    products = {}
    converter_status = {}
    for case in cases:
        model = manifest["models"][case]
        case_root = run_root / case
        case_root.mkdir(parents=True)
        model_cpp = verify_record(root, model["model_cpp"])
        model_bin = verify_record(root, model["model_bin"])
        calibration_list = _calibration_list(root, model, case_root / "calibration-inputs.txt")
        if include_converter:
            converter = model["converter_args"]
            _verify_converter_arguments(converter)
            replacements = {
                "model.onnx": str(verify_record(root, model["onnx"])),
                "yf224-full.onnx": str(verify_record(root, model["onnx"])),
                "calib224/inputs.txt": str(calibration_list),
            }
            argv = [python, str(host["qnn-onnx-converter"]),
                    *_arguments(converter[1:], replacements, f"{case} converter args")]
            convert_root = case_root / "convert"
            convert_root.mkdir()
            _run(argv, cwd=convert_root, env=environment, log=case_root / "converter.log")
            generated_cpp = _require_output(convert_root / "model.cpp", case_root / "converter.log")
            generated_bin = _require_output(convert_root / "model.bin", case_root / "converter.log")
            converter_status[case] = {
                "model_cpp": _converter_source_status(generated_cpp, model_cpp),
                "model_bin": "exact" if _digest(generated_bin) == _digest(model_bin) else None,
            }
            if converter_status[case]["model_bin"] is None:
                raise ReproductionError(f"{case} converter output mismatch: model.bin")
        library_args = model.get("model_library_args")
        expected_prefix = ["qnn-model-lib-generator", "-c", "model.cpp", "-b", "model.bin",
                           "-l", "model", "-o", ".", "-t"]
        if (not isinstance(library_args, list) or library_args[:10] != expected_prefix
                or len(library_args) != 11):
            raise ReproductionError(f"{case} model-library args do not match the pinned generator form")
        libraries = {}
        for target in targets:
            build = case_root / f"build-{target}"
            build.mkdir()
            argv = [str(host["qnn-model-lib-generator"]),
                    *library_args[1:10], target]
            # Replace only the source operands, preserving the recorded option order.
            argv[2] = str(model_cpp)
            argv[4] = str(model_bin)
            log = case_root / f"model-library-{target}.log"
            target_environment = environment.copy()
            target_environment["LC_ALL"] = "C" if target == "aarch64-android" else "en_US.UTF-8"
            target_environment["LANG"] = target_environment["LC_ALL"]
            _run(argv, cwd=build, env=target_environment, log=log)
            generated = _require_output(build / target / "libmodel.so", log)
            if target == "x86_64-linux-clang" and 'make CXX="clang++"' not in log.read_text(errors="replace"):
                raise ReproductionError("QAIRT did not select the pinned clang++ command for the x86 build")
            record = model["host_model_library"] if target == "x86_64-linux-clang" else model["model_library"]
            expected = verify_record(root, record)
            if _digest(generated) != _digest(expected):
                actual = _digest(generated)
                raise ReproductionError(
                    f"{case}/{target} library mismatch: got {actual['sha256']}, "
                    f"expected {record['sha256']}; generated output was preserved"
                )
            libraries[target] = generated
            products[f"{case}/{target}/libmodel.so"] = _digest(generated)
        context_dir = case_root / "cpu-context"
        context_dir.mkdir()
        context_args = _arguments(model["cpu_context_args"], {
            "@HOST_MODEL_LIBRARY@": str(libraries["x86_64-linux-clang"]),
            "@CPU_BACKEND@": str(host["libQnnCpu.so"]),
            "@CONTEXT_DIR@": str(context_dir),
        }, f"{case} CPU context args")
        context_log = case_root / "cpu-context.log"
        _run([str(host["qnn-context-binary-generator"]), *context_args],
             cwd=case_root, env=environment, log=context_log)
        context = _require_output(context_dir / "context.bin.bin", context_log)
        expected_context = verify_record(root, model["cpu_context"])
        if _digest(context) != _digest(expected_context):
            raise ReproductionError(f"{case} CPU context hash mismatch")
        products[f"{case}/cpu-context"] = _digest(context)

        input_list = case_root / "input-list.txt"
        native_input = verify_record(root, model["native_input"])
        input_list.write_text(f"{_input_list_path(native_input)}\n")
        output_dir = case_root / "cpu-output"
        output_dir.mkdir()
        runtime_args = _arguments(model["cpu_runtime_args"], {
            "@CPU_BACKEND@": str(host["libQnnCpu.so"]),
            "@CPU_CONTEXT@": str(context),
            "@INPUT_LIST@": str(input_list),
            "@OUTPUT_DIR@": str(output_dir),
        }, f"{case} CPU runtime args")
        runtime_log = case_root / "cpu-runtime.log"
        _run([str(host["qnn-net-run"]), *runtime_args],
             cwd=case_root, env=environment, log=runtime_log)
        _check_execution_metadata(_require_output(
            output_dir / "execution_metadata.yaml", runtime_log), model, runtime_args)
        for output in model_outputs(model):
            generated = _require_output(_below(
                output_dir, Path(output["device"]).relative_to("output")), runtime_log)
            expected = verify_record(root, output["reference"])
            if _digest(generated) != _digest(expected):
                raise ReproductionError(f"{case}/{output['name']} native CPU output mismatch")
            if "runtime_metadata" in output:
                metadata = _require_output(_below(
                    output_dir, Path(output["metadata_device"]).relative_to("output")), runtime_log)
                try:
                    validate_runtime_metadata(metadata, output, model["dtype"])
                except ManifestError as error:
                    raise ReproductionError(str(error)) from error
            products[f"{case}/{output['name']}"] = _digest(generated)
    return products, converter_status


def reproduce_fixtures(manifest_path: Path, chroot_path: Path, qairt_root: Path,
                       ndk_root: Path, unwind_library: Path, host_cxx: Path, output_root: Path,
                       *, cases=None, targets=None, include_converter=False,
                       python="python3.12", python_site_packages=None) -> dict:
    """Rebuild accepted artifacts twice using only the QAIRT CPU backend."""
    manifest = validate_fixtures(manifest_path, chroot_path)
    specification = manifest.get("reproduction")
    if not isinstance(specification, dict) or specification.get("schema") != 1:
        raise ReproductionError("manifest lacks a schema-1 reproduction contract")
    for key, root in (("qairt_tree_sha256", qairt_root), ("ndk_tree_sha256", ndk_root)):
        expected = specification.get(key)
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ReproductionError(f"reproduction contract lacks {key}")
        actual = tree_digest(root)
        if actual != expected:
            raise ReproductionError(f"{key} mismatch: got {actual}, expected {expected}")
    required_host = {"qnn-model-lib-generator", "qnn-context-binary-generator",
                     "qnn-net-run", "libQnnCpu.so"}
    if include_converter:
        required_host.add("qnn-onnx-converter")
    host_files = specification.get("host_files")
    if not isinstance(host_files, dict) or not required_host <= set(host_files):
        raise ReproductionError("reproduction contract lacks required host tool hashes")
    if set(specification.get("ndk_files", {})) != {"libc++.so.1", "libc++abi.so.1"}:
        raise ReproductionError("reproduction contract lacks the NDK C++ runtime hashes")
    models = manifest["models"]
    selected = tuple(cases or models.keys())
    if (not selected or len(set(selected)) != len(selected)
            or any(case not in models for case in selected)
            or any(not re.fullmatch(r"[A-Za-z0-9_.-]+", case) or case in {".", ".."}
                   for case in selected)):
        raise ReproductionError("unknown, unsafe, or duplicate reproduction case")
    for case in selected:
        model = models[case]
        verify_record(manifest_path.resolve().parent, model.get("host_model_library"))
        _verify_converter_arguments(model["converter_args"])
        for key in ("cpu_context_args", "cpu_runtime_args"):
            if not isinstance(model.get(key), list) or not all(isinstance(value, str) for value in model[key]):
                raise ReproductionError(f"{case} lacks exact {key}")
        for placeholder, key in (("@CPU_BACKEND@", "cpu_runtime_args"),
                                 ("@CPU_CONTEXT@", "cpu_runtime_args"),
                                 ("@INPUT_LIST@", "cpu_runtime_args"),
                                 ("@OUTPUT_DIR@", "cpu_runtime_args"),
                                 ("@HOST_MODEL_LIBRARY@", "cpu_context_args"),
                                 ("@CPU_BACKEND@", "cpu_context_args"),
                                 ("@CONTEXT_DIR@", "cpu_context_args")):
            if placeholder not in model[key]:
                raise ReproductionError(f"{case}/{key} lacks {placeholder}")
        expected_runtime = [
            "--backend", "@CPU_BACKEND@", "--retrieve_context", "@CPU_CONTEXT@",
            "--input_list", "@INPUT_LIST@", "--output_dir", "@OUTPUT_DIR@",
            "--use_native_input_files", "--use_native_output_files", "--num_inferences=1",
        ]
        expected_context = [
            "--model", "@HOST_MODEL_LIBRARY@", "--backend", "@CPU_BACKEND@",
            "--output_dir", "@CONTEXT_DIR@", "--binary_file", "context.bin",
        ]
        if model["cpu_runtime_args"] != expected_runtime:
            raise ReproductionError(f"{case} CPU runtime differs from the exact native CPU command")
        if model["cpu_context_args"] != expected_context:
            raise ReproductionError(f"{case} CPU context differs from the exact generation command")
        _bound_options(model["cpu_runtime_args"], {
            "--backend": "@CPU_BACKEND@",
            "--retrieve_context": "@CPU_CONTEXT@",
            "--input_list": "@INPUT_LIST@",
            "--output_dir": "@OUTPUT_DIR@",
        }, f"{case} CPU runtime")
        _bound_options(model["cpu_context_args"], {
            "--model": "@HOST_MODEL_LIBRARY@",
            "--backend": "@CPU_BACKEND@",
            "--output_dir": "@CONTEXT_DIR@",
            "--binary_file": "context.bin",
        }, f"{case} CPU context")
        if "--retrieve_context" in model["cpu_context_args"]:
            raise ReproductionError(f"{case} CPU context generator must create, not retrieve, a context")
        runtime = model["cpu_runtime_args"]
        if (runtime.count("--use_native_input_files") != 1
                or runtime.count("--use_native_output_files") != 1
                or any("libQnnHta" in value for value in runtime)
                or any("libQnnHta" in value for value in model["cpu_context_args"])):
            raise ReproductionError(f"{case} CPU runtime is not native and CPU-only")
    targets = _targets(targets)
    if output_root.exists() or output_root.is_symlink():
        raise ReproductionError("reproduction output root must not already exist or be a symlink")
    output_root = output_root.resolve()
    accepted_root = manifest_path.resolve().parent
    if output_root == accepted_root or output_root in accepted_root.parents:
        raise ReproductionError("reproduction output cannot replace the accepted artifact root")
    for sdk_root in (qairt_root.resolve(), ndk_root.resolve()):
        if (output_root == sdk_root or output_root in sdk_root.parents
                or sdk_root in output_root.parents):
            raise ReproductionError("reproduction output must be disjoint from QAIRT and NDK trees")
    unwind = _explicit_file(unwind_library, specification["unwind"], "host libunwind")
    host_cxx = _explicit_file(host_cxx, specification["host_cxx"], "host C++ compiler")
    compiler = subprocess.run([host_cxx, "--version"], text=True, capture_output=True,
                              timeout=30, check=False)
    compiler_version = compiler.stdout.strip().splitlines()[0] if compiler.stdout.strip() else ""
    if compiler.returncode or not compiler_version:
        raise ReproductionError("pinned host C++ compiler cannot report its version")
    if include_converter:
        if "python" not in specification:
            raise ReproductionError("ONNX conversion lacks a pinned Python 3.12 interpreter record")
        _explicit_file(Path(python), specification["python"], "Python 3.12 interpreter")
        if python_site_packages is None or not Path(python_site_packages).is_dir():
            raise ReproductionError("ONNX conversion requires --python-site-packages")
        expected_tree = specification.get("python_site_packages", {}).get("tree_sha256")
        if not isinstance(expected_tree, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_tree):
            raise ReproductionError("reproduction contract lacks python_site_packages tree hash")
        actual_tree = tree_digest(Path(python_site_packages))
        if actual_tree != expected_tree:
            raise ReproductionError(
                f"python_site_packages tree mismatch: got {actual_tree}, expected {expected_tree}")
        try:
            version = subprocess.run(
                [python, "-c", "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')"],
                text=True, capture_output=True, timeout=30, check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise ReproductionError("Python 3.12 interpreter probe timed out") from error
        if version.returncode or version.stdout.strip() != "3.12":
            raise ReproductionError("ONNX conversion requires an explicit Python 3.12 interpreter")
    runs = []
    for number in (1, 2):
        run_root = output_root / f"run-{number}"
        run_root.mkdir(parents=True)
        runs.append(_one_run(manifest_path, manifest, qairt_root.resolve(), ndk_root.resolve(),
                             unwind, host_cxx, run_root, selected, targets,
                             include_converter, python, python_site_packages))
    if runs[0] != runs[1]:
        products0, status0 = runs[0]
        products1, status1 = runs[1]
        differing = [key for key in products0.keys() | products1.keys()
                     if products0.get(key) != products1.get(key)]
        if status0 != status1:
            differing.append("converter_status")
        raise ReproductionError(f"two clean CPU rebuilds differ: {', '.join(sorted(differing))}")
    report = {
        "schema": 1,
        "device": "kebab",
        "backend": "QnnCpu",
        "hta_context_generated": False,
        "converter": "executed" if include_converter else "not run; hashed model.cpp/model.bin inputs",
        "cases": list(selected),
        "targets": list(targets),
        "rebuilds": 2,
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "qairt_tree_sha256": specification["qairt_tree_sha256"],
        "ndk_tree_sha256": specification["ndk_tree_sha256"],
        "host_cxx_sha256": specification["host_cxx"]["sha256"],
        "host_cxx_version": compiler_version,
        "target_locales": {"x86_64-linux-clang": "en_US.UTF-8", "aarch64-android": "C"},
        "unwind_sha256": specification["unwind"]["sha256"],
        "products": runs[0][0],
        "converter_status": runs[0][1],
        "exact_converter_outputs": (
            all(status["model_cpp"]["exact"] for status in runs[0][1].values())
            if include_converter else None
        ),
    }
    if include_converter:
        report["python_sha256"] = specification["python"]["sha256"]
        report["python_site_packages_tree_sha256"] = expected_tree
    (output_root / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )
    return report


def _readelf(path: Path, readelf: str, *options: str) -> str:
    try:
        result = subprocess.run([readelf, *options, str(path)], text=True,
                                capture_output=True, timeout=30, check=False)
    except subprocess.TimeoutExpired as error:
        raise ReproductionError(f"readelf timed out for {path.name}") from error
    if result.returncode:
        raise ReproductionError(f"readelf failed for {path.name}: {result.stderr.strip()}")
    return result.stdout


def validate_elf_closure(chroot_path: Path, fixture_path: Path | None = None, *,
                         readelf="readelf") -> dict:
    """Require every recorded AArch64 ELF interpreter and DT_NEEDED dependency."""
    root = chroot_path.resolve().parent
    manifest = load_json(chroot_path)
    if manifest.get("schema") != 1 or manifest.get("device") != "kebab":
        raise ReproductionError("not a schema-1 kebab chroot manifest")
    base_records = manifest.get("files")
    if not isinstance(base_records, dict) or not base_records:
        raise ReproductionError("chroot has no hashed file records")
    records = dict(base_records)
    if fixture_path is not None:
        if fixture_path.resolve().parent != root:
            raise ReproductionError("fixture and chroot manifests have different artifact roots")
        fixtures = validate_fixtures(fixture_path, chroot_path)
        for name, record in fixtures["qairt"]["files"].items():
            records[f"qairt/{name}"] = record
        records["qairt/backend_staged"] = fixtures["qairt"]["backend_staged"]
    if not records:
        raise ReproductionError("chroot has no hashed file records")
    paths = {}
    for name, record in records.items():
        try:
            path = verify_record(root, record)
        except ManifestError as error:
            raise ReproductionError(f"chroot/{name}: {error}") from error
        paths["/" + Path(record["path"]).relative_to("rootfs").as_posix()] = path
    elf = {}
    for absolute, path in paths.items():
        with path.open("rb") as stream:
            if stream.read(4) != b"\x7fELF":
                continue
        header = _readelf(path, readelf, "-h")
        if "Class:" not in header or "ELF64" not in header or "AArch64" not in header:
            raise ReproductionError(f"{absolute} is not an AArch64 ELF64 artifact")
        program = _readelf(path, readelf, "-l")
        dynamic = _readelf(path, readelf, "-d")
        interpreter = re.search(r"Requesting program interpreter:\s*([^\]\s]+)", program)
        needed = re.findall(r"\(NEEDED\).*?\[([^]]+)\]", dynamic)
        search = re.findall(r"\((?:RPATH|RUNPATH)\).*?\[([^]]+)\]", dynamic)
        elf[absolute] = {
            "interpreter": interpreter.group(1) if interpreter else None,
            "needed": needed,
            "search": search,
        }
    if not elf:
        raise ReproductionError("chroot contains no AArch64 ELF artifacts")
    required = {
        "/system/bin/linker64",
        "/vendor/bin/qnn-net-run",
        "/vendor/bin/qnn-context-binary-generator",
        "/vendor/lib64/qairt/libQnnHta.so",
        "/vendor/lib64/qairt/libQnnHtaNetRunExtensions.so",
        "/vendor/lib64/libdmabufheap.so",
    }
    for absolute, info in elf.items():
        interpreter = info["interpreter"]
        if interpreter and interpreter not in paths:
            raise ReproductionError(f"{absolute} has unrecorded ELF interpreter {interpreter}")
        if interpreter and interpreter not in elf:
            raise ReproductionError(f"{absolute} has a non-ELF interpreter {interpreter}")
    if not required <= set(elf):
        raise ReproductionError(f"chroot lacks required ELF runtime artifacts: {sorted(required - set(elf))}")
    search_defaults = ["/system/lib64", "/vendor/lib64", "/vendor/lib64/qairt"]
    for absolute in elf:
        queue = deque([absolute])
        seen = set()
        while queue:
            current = queue.popleft()
            if current in seen:
                continue
            seen.add(current)
            info = elf.get(current)
            if info is None:
                raise ReproductionError(f"{absolute} reaches non-ELF dependency {current}")
            for needed in info["needed"]:
                candidates = []
                for search_list in info["search"]:
                    for entry in search_list.split(":"):
                        entry = entry.replace("$ORIGIN", posixpath.dirname(current))
                        entry = entry.replace("${ORIGIN}", posixpath.dirname(current))
                        if entry.startswith("/"):
                            candidates.append(posixpath.normpath(posixpath.join(entry, needed)))
                candidates.extend(posixpath.normpath(posixpath.join(directory, needed))
                                  for directory in search_defaults)
                resolved = next((candidate for candidate in candidates if candidate in paths), None)
                if resolved is None:
                    raise ReproductionError(f"{current} has unresolved DT_NEEDED {needed}")
                queue.append(resolved)
    return {"schema": 1, "device": "kebab", "elf_files": len(elf), "dependencies_closed": True}
