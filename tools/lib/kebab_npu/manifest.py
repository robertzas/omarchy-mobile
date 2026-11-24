# SPDX-License-Identifier: MIT
"""Private artifact manifests and fail-closed QAIRT/model validation."""

from __future__ import annotations

import hashlib
import json
import math
import re
import stat
from pathlib import Path

from .firmware import file_record

QAIRT_VERSION = "2.52.0.261104115025"
NDK_VERSION = "r26d"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")


class ManifestError(ValueError):
    """A manifest is missing, ambiguous, stale, or unsafe to stage."""


def load_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ManifestError(f"cannot read JSON manifest {path}: {error}") from error


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")
    temporary.replace(path)


def _relative(root: Path, value: str) -> Path:
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ManifestError(f"unsafe artifact path: {value!r}")
    root = root.resolve()
    path = (root / relative).resolve()
    if root != path and root not in path.parents:
        raise ManifestError(f"artifact escapes private root: {value!r}")
    return path


def make_record(root: Path, path: Path) -> dict[str, int | str]:
    root = root.resolve()
    resolved = path.resolve()
    if root != resolved and root not in resolved.parents:
        raise ManifestError(f"artifact {path} is outside private root {root}")
    if not path.is_file() or path.is_symlink():
        raise ManifestError(f"artifact is not a regular, non-symlink file: {path}")
    relative = path.relative_to(root)
    return {
        "path": relative.as_posix(),
        "mode": stat.S_IMODE(path.stat().st_mode),
        **file_record(path),
    }


def verify_record(root: Path, record, *, nonempty=True) -> Path:
    if not isinstance(record, dict) or not isinstance(record.get("path"), str):
        raise ManifestError("artifact record has no relative path")
    if not isinstance(record.get("sha256"), str) or not HEX64.fullmatch(record["sha256"]):
        raise ManifestError(f"artifact has no SHA-256: {record.get('path')}")
    if not isinstance(record.get("bytes"), int) or record["bytes"] < 0:
        raise ManifestError(f"artifact has no valid size: {record['path']}")
    if nonempty and record["bytes"] == 0:
        raise ManifestError(f"artifact is empty: {record['path']}")
    if (root / Path(record["path"])).is_symlink():
        raise ManifestError(f"artifact must not be a symlink: {record['path']}")
    path = _relative(root, record["path"])
    if not path.is_file() or path.is_symlink():
        raise ManifestError(f"missing regular artifact: {record['path']}")
    actual = file_record(path)
    if actual != {"bytes": record["bytes"], "sha256": record["sha256"]}:
        raise ManifestError(f"artifact hash or size mismatch: {record['path']}")
    if "mode" in record:
        if not isinstance(record["mode"], int) or not 0 <= record["mode"] <= 0o777:
            raise ManifestError(f"artifact has an invalid mode: {record['path']}")
        if stat.S_IMODE(path.stat().st_mode) != record["mode"]:
            raise ManifestError(f"artifact mode mismatch: {record['path']}")
    return path


def _verify_records(root: Path, records, label: str) -> None:
    if not isinstance(records, dict) or not records:
        raise ManifestError(f"{label} has no artifact records")
    for name, record in records.items():
        try:
            verify_record(root, record)
        except ManifestError as error:
            raise ManifestError(f"{label}/{name}: {error}") from error


def _verify_dataset(root: Path, dataset, label: str, minimum: int) -> set[str]:
    if not isinstance(dataset, dict) or not isinstance(dataset.get("unique_count"), int):
        raise ManifestError(f"{label} has no unique_count")
    manifest = verify_record(root, dataset.get("manifest"))
    content = load_json(manifest)
    records = content.get("files") if isinstance(content, dict) else None
    if not isinstance(content, dict) or content.get("schema") != 1 or not isinstance(records, list):
        raise ManifestError(f"{label} dataset is not a schema-1 file list")
    hashes = set()
    for record in records:
        verify_record(manifest.parent, record)
        hashes.add(record["sha256"])
    if len(hashes) != len(records) or dataset["unique_count"] != len(hashes):
        raise ManifestError(f"{label} unique_count does not match unique file hashes")
    if len(hashes) < minimum:
        raise ManifestError(f"{label} has {len(hashes)} unique files; need at least {minimum}")
    return hashes


def _verify_quantization(value, label: str) -> None:
    if (not isinstance(value, dict) or not isinstance(value.get("scale"), (int, float))
            or isinstance(value["scale"], bool)):
        raise ManifestError(f"{label} has no quantization scale")
    if not math.isfinite(value["scale"]) or value["scale"] <= 0:
        raise ManifestError(f"{label} has an invalid quantization scale")
    if (not isinstance(value.get("offset"), int) or isinstance(value["offset"], bool)
            or not -255 <= value["offset"] <= 255):
        raise ManifestError(f"{label} has an invalid quantization offset")


def model_outputs(model: dict) -> list[dict]:
    """Return all graph outputs; the legacy single-output form is normalized."""
    if "outputs" in model:
        return model["outputs"]
    return [{
        "name": "output",
        "shape": model.get("output_shape"),
        "device": model.get("device_output"),
        "reference": model.get("native_cpu_output"),
    }]


def _verify_output_path(value, label: str) -> None:
    if (not isinstance(value, str) or not value.startswith("output/")
            or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+", value)
            or any(part in {".", ".."} for part in Path(value).parts)):
        raise ManifestError(f"{label} has an unsafe device path")


def validate_runtime_metadata(path: Path, output: dict, dtype: str) -> dict:
    """Validate one QNN native-output sidecar against the declared tensor."""
    metadata = load_json(path)
    if not isinstance(metadata, dict):
        raise ManifestError("runtime output metadata is not an object")
    expected_dtype = {
        "float32": "QNN_DATATYPE_FLOAT_32",
        "uint8": "QNN_DATATYPE_UFIXED_POINT_8",
    }.get(dtype)
    if expected_dtype is None:
        raise ManifestError(f"unsupported runtime metadata dtype {dtype!r}")
    if metadata.get("Datatype") != expected_dtype:
        raise ManifestError(f"runtime output {output['name']} has the wrong dtype")
    shape = output.get("shape")
    if metadata.get("Rank") != len(shape) or metadata.get("Dimensions") != shape:
        raise ManifestError(f"runtime output {output['name']} has the wrong shape")
    if dtype == "uint8":
        parameters = metadata.get("QuantaziationParams")
        quantization = output.get("quantization", {})
        if not isinstance(parameters, dict) or parameters.get("Type") != "SCALE_OFFSET":
            raise ManifestError(f"runtime output {output['name']} lacks scale-offset quantization")
        scale = parameters.get("Scale")
        if (not isinstance(scale, (int, float)) or isinstance(scale, bool)
                or not math.isfinite(scale)
                or not math.isclose(scale, quantization.get("scale", 0),
                                    rel_tol=1e-5, abs_tol=1e-12)):
            raise ManifestError(f"runtime output {output['name']} has the wrong quantization scale")
        if parameters.get("Offset") != quantization.get("offset"):
            raise ManifestError(f"runtime output {output['name']} has the wrong quantization offset")
    return metadata


def _verify_runtime_args(name: str, args) -> None:
    if not isinstance(args, list) or not all(isinstance(value, str) for value in args):
        raise ManifestError(f"model {name} has no exact runtime argument list")
    expected = {
        "--backend": "/vendor/lib64/qairt/libQnnHta.so",
        "--retrieve_context": "@CONTEXT@",
        "--input_list": "@INPUT_LIST@",
        "--output_dir": "@OUTPUT_DIR@",
    }
    for option, value in expected.items():
        if any(argument.startswith(option + "=") for argument in args):
            raise ManifestError(f"model {name} must use separate {option} and value arguments")
        indices = [index for index, argument in enumerate(args) if argument == option]
        if len(indices) != 1 or indices[0] + 1 >= len(args):
            raise ManifestError(f"model {name} must have exactly one {option} option")
        if args[indices[0] + 1] != value:
            raise ManifestError(
                f"model {name} has an unbound or non-HTA {option} value"
            )
    for flag in ("--use_native_input_files", "--use_native_output_files"):
        if args.count(flag) != 1:
            raise ManifestError(f"model {name} lacks required native/context option {flag}")
    for deprecated in ("--input_data_type", "--output_data_type"):
        if any(value == deprecated or value.startswith(deprecated + "=") for value in args):
            raise ManifestError(f"model {name} uses deprecated IO conversion {deprecated}")


def _verify_model(root: Path, name: str, model) -> set[str]:
    if not isinstance(model, dict):
        raise ManifestError(f"model {name} is not an object")
    if model.get("backend") != "QnnHta" or model.get("allow_cpu_fallback") is not False:
        raise ManifestError(f"model {name} does not require exclusive QnnHta execution")
    if model.get("layout") != "NHWC" or model.get("dtype") not in {"float32", "uint8"}:
        raise ManifestError(f"model {name} must declare native NHWC float32 or uint8 output")
    if model.get("input_dtype") not in {"float32", "uint8"}:
        raise ManifestError(f"model {name} has no native input dtype")
    input_shape = model.get("input_shape")
    if not isinstance(input_shape, list) or not input_shape or any(
            not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in input_shape):
        raise ManifestError(f"model {name} has no valid native input shape")
    for artifact in ("onnx", "context", "native_input"):
        verify_record(root, model.get(artifact), nonempty=True)
    input_size = 4 if model["input_dtype"] == "float32" else 1
    if model["input_dtype"] == "uint8":
        _verify_quantization(model.get("input_quantization"), f"{name} input")
    if model["native_input"]["bytes"] != input_size * math.prod(input_shape):
        raise ManifestError(f"model {name} native input size does not match its shape")
    outputs = model_outputs(model)
    if not isinstance(outputs, list) or not outputs:
        raise ManifestError(f"model {name} has no native outputs")
    output_size = 4 if model["dtype"] == "float32" else 1
    output_names = set()
    device_paths = set()
    metadata_paths = set()
    for output in outputs:
        if (not isinstance(output, dict) or not isinstance(output.get("name"), str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]+", output.get("name", ""))):
            raise ManifestError(f"model {name} has an invalid output name")
        if output["name"] in output_names:
            raise ManifestError(f"model {name} has a duplicate output name")
        output_names.add(output["name"])
        shape = output.get("shape")
        if not isinstance(shape, list) or not shape or any(
                not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in shape):
            raise ManifestError(f"model {name}/{output['name']} has no valid output shape")
        device = output.get("device", "")
        _verify_output_path(device, f"model {name}/{output['name']}")
        if device in device_paths:
            raise ManifestError(f"model {name} has a duplicate device output path")
        device_paths.add(device)
        if model["dtype"] == "uint8":
            _verify_quantization(output.get("quantization"), f"{name}/{output['name']}")
        if "metadata_device" in output and "runtime_metadata" not in output:
            raise ManifestError(f"model {name}/{output['name']} has a metadata path without a record")
        if model["dtype"] == "uint8" and "runtime_metadata" not in output:
            raise ManifestError(f"model {name}/{output['name']} lacks runtime quantization metadata")
        if "runtime_metadata" in output:
            metadata_device = output.get("metadata_device", "")
            _verify_output_path(metadata_device,
                                f"model {name}/{output['name']} metadata")
            if metadata_device in metadata_paths:
                raise ManifestError(f"model {name} has a duplicate metadata device path")
            metadata_paths.add(metadata_device)
            metadata = verify_record(root, output.get("runtime_metadata"))
            validate_runtime_metadata(metadata, output, model["dtype"])
        reference = verify_record(root, output.get("reference"), nonempty=True)
        if output["reference"]["bytes"] != output_size * math.prod(shape):
            raise ManifestError(f"model {name}/{output['name']} reference size does not match shape")
    _verify_runtime_args(name, model.get("runtime_args"))
    tolerance = model.get("tolerance")
    if not isinstance(tolerance, dict):
        raise ManifestError(f"model {name} has no numerical tolerance")
    for key in ("absolute", "relative", "correlation"):
        if (not isinstance(tolerance.get(key), (float, int))
                or isinstance(tolerance[key], bool) or not math.isfinite(tolerance[key])):
            raise ManifestError(f"model {name} has invalid {key} tolerance")
    if tolerance["absolute"] < 0 or tolerance["relative"] < 0 or not 0 <= tolerance["correlation"] <= 1:
        raise ManifestError(f"model {name} has out-of-range numerical tolerance")
    if (not isinstance(model.get("converter_args"), list)
            or not all(isinstance(value, str) for value in model["converter_args"])):
        raise ManifestError(f"model {name} has no exact converter argument list")
    if ("model_library_args" in model
            and (not isinstance(model["model_library_args"], list)
                 or not all(isinstance(value, str) for value in model["model_library_args"]))):
        raise ManifestError(f"model {name} has an invalid model-library argument list")
    calibration = _verify_dataset(root, model.get("calibration"), f"{name} calibration", 1)
    held_out = _verify_dataset(root, model.get("held_out"), f"{name} held-out set", 1)
    if model.get("kind") == "full":
        if len(calibration) < 8:
            raise ManifestError(f"{name} needs more than the reference's seven calibration images")
        if calibration & held_out:
            raise ManifestError(f"{name} calibration and held-out sets overlap")
    return held_out


def validate_fixtures(path: Path, chroot_path: Path) -> dict:
    """Validate QAIRT CPU/model fixtures without treating them as HTA inputs."""
    root = path.resolve().parent
    manifest = load_json(path)
    if manifest.get("schema") != 1 or manifest.get("device") != "kebab":
        raise ManifestError("not a schema-1 kebab fixture manifest")
    qairt = manifest.get("qairt")
    if not isinstance(qairt, dict) or qairt.get("version") != QAIRT_VERSION:
        raise ManifestError(f"QAIRT fixtures must be exactly {QAIRT_VERSION}")
    if qairt.get("ndk_version") != NDK_VERSION:
        raise ManifestError(f"fixture model libraries must use {NDK_VERSION}")
    _verify_records(root, qairt.get("files"), "QAIRT fixtures")
    staged = verify_record(root, qairt.get("backend_staged"))
    if (not HEX64.fullmatch(qairt.get("backend_sdk_sha256", ""))
            or qairt["backend_staged"]["sha256"] != qairt["backend_sdk_sha256"]):
        raise ManifestError("fixture backend is not byte-identical to the selected SDK")

    chroot = load_json(chroot_path)
    if chroot.get("schema") != 1 or chroot.get("device") != "kebab":
        raise ManifestError("not a schema-1 kebab chroot manifest")
    if chroot.get("heap_alias") != {"qcom,system": "system"}:
        raise ManifestError("chroot lacks the qcom,system -> system heap alias")
    source = chroot.get("source")
    if (not isinstance(source, dict) or not source.get("device")
            or not source.get("build_id") or not source.get("build_type")):
        raise ManifestError("chroot has no exact device/build provenance")
    _verify_records(root, chroot.get("files"), "fixture chroot")

    models = manifest.get("models")
    if not isinstance(models, dict) or "conv1x1" not in models:
        raise ManifestError("fixture manifest lacks conv1x1")
    if not any(isinstance(model, dict) and model.get("kind") == "full"
               for model in models.values()):
        raise ManifestError("fixture manifest lacks a full model")
    for name, model in models.items():
        if model.get("hta_context") is not None:
            raise ManifestError(f"{name} unexpectedly claims an HTA context in CPU fixtures")
        for artifact in ("model_cpp", "model_bin", "model_library"):
            verify_record(root, model.get(artifact))
        # Reuse the strict model/tensor checks while keeping the two context
        # types explicitly separate in the fixture and stack manifests.
        validation_model = dict(model)
        validation_model["context"] = model["cpu_context"]
        _verify_model(root, name, validation_model)
    return manifest


def validate_stack(path: Path) -> dict:
    """Validate all offline N3 inputs against files below the manifest root."""
    root = path.resolve().parent
    manifest = load_json(path)
    if manifest.get("schema") != 1 or manifest.get("device") != "kebab":
        raise ManifestError("not a schema-1 kebab stack manifest")
    kernel = manifest.get("kernel")
    if not isinstance(kernel, dict) or not HEX40.fullmatch(kernel.get("source_commit", "")):
        raise ManifestError("kernel source commit is not a pinned full revision")
    if not kernel.get("source_repository", "").startswith("https://"):
        raise ManifestError("kernel source repository is missing")
    for key in ("config", "dtb"):
        verify_record(root, kernel.get(key))
    toolchain = kernel.get("toolchain")
    if not isinstance(toolchain, dict) or not toolchain.get("version"):
        raise ManifestError("kernel compiler version is missing")
    if not HEX64.fullmatch(toolchain.get("tree_sha256", "")):
        raise ManifestError("kernel compiler tree digest is missing")
    modules = kernel.get("modules")
    if not isinstance(modules, dict) or set(modules) != {
            "npu-power.ko", "npu-pas.ko", "msm_npu.ko", "msm-npu-probe"}:
        raise ManifestError("kernel manifest must contain exactly three modules and the native probe")
    _verify_records(root, modules, "kernel modules")

    qairt = manifest.get("qairt")
    if not isinstance(qairt, dict) or qairt.get("version") != QAIRT_VERSION:
        raise ManifestError(f"QAIRT must be exactly {QAIRT_VERSION}")
    if qairt.get("ndk_version") != NDK_VERSION:
        raise ManifestError(f"model library NDK must be exactly {NDK_VERSION}")
    _verify_records(root, qairt.get("files"), "QAIRT")
    sdk = qairt.get("backend_sdk")
    staged = qairt.get("backend_staged")
    verify_record(root, sdk)
    verify_record(root, staged)
    if sdk["sha256"] != staged["sha256"]:
        raise ManifestError("staged libQnnHta.so is not byte-identical to the selected SDK")
    chroot = manifest.get("chroot")
    if not isinstance(chroot, dict) or chroot.get("heap_alias") != {"qcom,system": "system"}:
        raise ManifestError("chroot lacks the qcom,system -> system dma-buf heap alias")
    _verify_records(root, chroot.get("files"), "chroot")

    models = manifest.get("models")
    if not isinstance(models, dict) or "conv1x1" not in models:
        raise ManifestError("manifest lacks the conv1x1 numerical fixture")
    full = [name for name, model in models.items() if isinstance(model, dict) and model.get("kind") == "full"]
    if not full:
        raise ManifestError("manifest lacks a full-model HTA context")
    for name, model in models.items():
        _verify_model(root, name, model)
    return manifest
